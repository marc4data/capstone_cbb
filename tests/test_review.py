"""R-011: reviewing a queued post (the app's buttons and scripts/review_post.py share this function), and the next-run time."""
import json
import sqlite3
from datetime import datetime, timezone

import pytest

from cbb import queries
from cbb.review import NotReviewable, review_post
from cbb.schedule import next_daily_run

DB, OPS = "DB", "OPS"


class Cursor:
    """SQLite behind the Snowflake cursor's interface: the real statements run, only the placeholder and table names differ."""

    def __init__(self, db):
        self.db, self.cur = db, None

    def execute(self, sql, params=()):
        sql = sql.replace(f"{DB}.{OPS}.", "").replace("%s", "?")
        self.cur = self.db.execute(sql, params)

    def fetchone(self):
        return self.cur.fetchone()

    @property
    def rowcount(self):
        return self.cur.rowcount


@pytest.fixture()
def queue():
    db = sqlite3.connect(":memory:")
    db.create_function("parse_json", 1, lambda s: s)
    db.execute("create table post_queue (post_id, run_id, series, platform, post_text, post_len, scheduled_for_utc, embargo_until_utc, "
               "review_status, content_hash, source_rows, images, approved_at_utc, approved_text_sha256, publish_status, platform_post_id, "
               "platform_url, published_at_utc, publish_error, publish_manifest)")
    db.execute("create table agent_action_log (run_id, run_time_utc, series, evidence, decision, action, outcome, model, "
               "prompt_version, tokens_in, tokens_out)")
    db.execute("insert into post_queue (post_id, run_id, series, platform, post_text, post_len, scheduled_for_utc, embargo_until_utc, review_status, content_hash, source_rows, images) values ('p1', 'r', 'slate', 'x', 't', 1, '2026-12-14', '2026-12-14', 'ready_for_review', 'h', '[]', '[]')")
    return db, Cursor(db)


def status(db, post_id="p1"):
    return db.execute("select review_status from post_queue where post_id = ?", (post_id,)).fetchone()[0]


def test_reject_needs_a_reason_and_changes_nothing_without_one(queue):
    db, cur = queue
    for reason in ("", "   "):
        with pytest.raises(ValueError, match="reason"):
            review_post(cur, DB, OPS, "p1", "reject", reason)
    assert status(db) == "ready_for_review" and db.execute("select count(*) from agent_action_log").fetchone()[0] == 0


def test_reject_and_approve_set_the_status_and_log_a_human_review(queue):
    db, cur = queue
    db.execute("insert into post_queue (post_id, run_id, series, platform, post_text, post_len, scheduled_for_utc, embargo_until_utc, review_status, content_hash, source_rows, images) values ('p2', 'r', 'leaders', 'x', 't', 1, '2026-12-14', '2026-12-14', 'ready_for_review', 'h2', '[]', '[]')")
    review_post(cur, DB, OPS, "p1", "reject", "rebuild on Saturday's lines", source="app")
    review_post(cur, DB, OPS, "p2", "approve", source="app")
    assert (status(db, "p1"), status(db, "p2")) == ("rejected", "approved")
    rows = db.execute("select series, action, outcome, decision, evidence from agent_action_log order by series").fetchall()
    assert [(r[0], r[1], r[2]) for r in rows] == [("leaders", "human_review", "approved"), ("slate", "human_review", "rejected")]
    assert json.loads(rows[1][3]) == {"post_id": "p1", "reason": "rebuild on Saturday's lines"} and json.loads(rows[1][4])["dag"] == "app"


@pytest.mark.parametrize("first, second", [("approve", "approve"), ("reject", "approve"), ("approve", "reject")])
def test_a_reviewed_post_cannot_be_reviewed_again(queue, first, second):
    db, cur = queue
    review_post(cur, DB, OPS, "p1", first, "why")
    with pytest.raises(NotReviewable):
        review_post(cur, DB, OPS, "p1", second, "why")
    assert db.execute("select count(*) from agent_action_log").fetchone()[0] == 1


def test_a_post_that_does_not_exist_is_not_reviewable(queue):
    with pytest.raises(NotReviewable, match="no post"):
        review_post(queue[1], DB, OPS, "nope", "approve")


def test_a_rejection_frees_the_weekly_slot(queue):
    db, cur = queue
    insert = queries.insert_post(DB, OPS).replace(f"{DB}.{OPS}.", "").replace("%s", "?")
    values = ("p9", "r", "slate", "x", "t", 1, "2026-12-14", "2026-12-14", "ready_for_review", "h", "[]", "[]", "h")
    assert db.execute(insert, values).rowcount == 0                      # p1 holds the slot
    review_post(cur, DB, OPS, "p1", "reject", "stale")
    assert db.execute(insert, values).rowcount == 1


def test_next_daily_run_is_the_next_12_utc():
    now = datetime(2026, 12, 14, 23, 37, tzinfo=timezone.utc)
    assert next_daily_run("0 12 * * *", now) == datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    assert next_daily_run("0 12 * * *", datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)) == datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    assert next_daily_run("0 12 * * *", datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)) == datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        next_daily_run("0 2 * * 1,2,3,4,6", now)
