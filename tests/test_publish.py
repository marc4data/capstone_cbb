"""R-057: approved posts go to social_publisher. The real SQL runs on SQLite behind the cursor's interface; soc is a fake runner,
so nothing here reaches X, Snowflake or a subprocess. Each guard has a staged break named in the report."""
import json
import sqlite3
import subprocess
from datetime import datetime

import pytest

from cbb import publish, queries
from cbb.config import load_config
from cbb.review import review_post

DB, OPS = "DB", "OPS"
CFG = load_config()
NOW = datetime(2026, 12, 22, 20, 0, 0)
TEXT = "Gonzaga beat Kentucky 85-70."


class Cursor:
    def __init__(self, db):
        self.db, self.cur = db, None

    def execute(self, sql, params=()):
        params = [p.isoformat(sep=" ") if isinstance(p, datetime) else p for p in params]
        self.cur = self.db.execute(sql.replace(f"{DB}.{OPS}.", "").replace("%s", "?"), params)

    def fetchone(self):
        return self.cur.fetchone()

    def fetchall(self):
        return self.cur.fetchall()

    @property
    def rowcount(self):
        return self.cur.rowcount


@pytest.fixture()
def q():
    db = sqlite3.connect(":memory:")
    db.create_function("parse_json", 1, lambda s: s)
    db.execute("create table post_queue (post_id, run_id, series, platform, post_text, post_len, scheduled_for_utc, embargo_until_utc, "
               "review_status, content_hash, source_rows, images, approved_at_utc, approved_text_sha256, publish_status, platform_post_id, "
               "platform_url, published_at_utc, publish_error, publish_manifest)")
    db.execute("create table agent_action_log (run_id, run_time_utc, series, evidence, decision, action, outcome, model, "
               "prompt_version, tokens_in, tokens_out)")
    return db, Cursor(db)


def add(db, post_id="p1", series="digest", status="ready_for_review", scheduled="2026-12-22 16:00:00", text=TEXT, images="[]"):
    db.execute("insert into post_queue (post_id, run_id, series, platform, post_text, post_len, scheduled_for_utc, embargo_until_utc, review_status, "
               "content_hash, source_rows, images) values (?, 'r', ?, 'x', ?, 1, ?, ?, ?, ?, '[]', ?)",
               (post_id, series, text, scheduled, scheduled, status, post_id, images))


def approve(cur, post_id="p1"):
    return review_post(cur, DB, OPS, post_id, "approve", source="app")


def row(db, post_id="p1"):
    db.row_factory = sqlite3.Row
    r = dict(db.execute("select * from post_queue where post_id = ?", (post_id,)).fetchone())
    db.row_factory = None
    return r


class Soc:
    """A fake `publish-external` that applies the same hash rule as the real one and records every manifest it is handed."""

    def __init__(self, status="published", reason=None):
        self.status, self.reason, self.manifests = status, reason, []

    def __call__(self, cmd, input, **kw):
        # exactly soc's documented form: the manifest on stdin means no file argument (a "-" is read as a file name: found by the first real run)
        assert cmd == [CFG["publish"]["uv"], "run", "--directory", CFG["publish"]["soc_repo"], "publish-external"]
        man = json.loads(input)
        self.manifests.append(man)
        if publish.sha256_text(man["text"]) != man["approved_text_sha256"]:
            out = {"status": "refused", "reason": "the text does not match approved_text_sha256: it is not the text Marc approved"}
        elif man["dry_run"]:
            out = {"status": "dry_run", "reason": None}
        else:
            out = {"status": self.status, "reason": self.reason, "platform_post_id": "123", "url": "https://x.com/i/status/123"}
        code = {"published": 0, "dry_run": 0, "outcome_unknown": 3}.get(out["status"], 1)
        return subprocess.CompletedProcess(cmd, code, json.dumps(out) + "\n", "")


def cfg(live):
    return {**CFG, "publish": {**CFG["publish"], "live": live}}


def run(cur, soc, live=True, now=NOW, alerts=None):
    return publish.run_once(cur, DB, OPS, cfg(live), now, runner=soc, alert=(alerts.append if alerts is not None else (lambda t: None)))


def test_a_post_that_was_not_approved_is_never_sent(q):
    db, cur = q
    add(db)
    approve(cur)                                                          # the pin and the time exist, as after a real approval ...
    soc = Soc()
    for status in ("ready_for_review", "rejected"):
        db.execute("update post_queue set review_status = ?", (status,))   # ... so only the status can keep the post back
        assert run(cur, soc)["due"] == 0
    assert soc.manifests == []


def test_approved_but_not_due_is_not_sent_and_due_is_sent_once(q):
    db, cur = q
    add(db, scheduled="2026-12-23 16:00:00")                              # tomorrow 8 AM Pacific
    approve(cur)
    soc = Soc()
    db.execute("update post_queue set scheduled_for_utc = '2999-01-01 00:00:00', approved_at_utc = '2026-12-22 19:00:00'")
    assert run(cur, soc)["due"] == 0 and soc.manifests == []              # not due: the series' time is in the future
    db.execute("update post_queue set scheduled_for_utc = '2026-12-22 16:00:00'")
    first = run(cur, soc)
    assert first["results"]["p1"]["status"] == "published" and len(soc.manifests) == 1
    assert run(cur, soc)["due"] == 0 and len(soc.manifests) == 1          # a second run sends nothing
    r = row(db)
    assert (r["publish_status"], r["platform_post_id"], r["platform_url"]) == ("published", "123", "https://x.com/i/status/123")
    assert r["published_at_utc"] and r["publish_error"] is None
    assert db.execute("select outcome from agent_action_log where action = 'publish'").fetchall() == [("published_to_x",)]


def test_due_is_the_later_of_the_series_time_and_the_approval(q):
    db, cur = q
    add(db, scheduled="2026-12-20 17:00:00")                              # two days ago: due the moment it is approved
    approve(cur)
    db.execute("update post_queue set approved_at_utc = '2026-12-22 19:55:00'")
    soc = Soc()
    assert run(cur, soc, now=datetime(2026, 12, 22, 19, 50))["due"] == 0   # approved at 19:55, ten minutes of clock before that: not yet
    assert run(cur, soc, now=datetime(2026, 12, 22, 20, 0))["due"] == 1
    assert publish.due_at(datetime(2026, 12, 20, 17), datetime(2026, 12, 22, 19, 55)) == datetime(2026, 12, 22, 19, 55)


def test_oldest_due_goes_first(q):
    db, cur = q
    add(db, "late", scheduled="2026-12-22 18:00:00")
    add(db, "early", scheduled="2026-12-22 12:00:00")
    approve(cur, "late"), approve(cur, "early")
    db.execute("update post_queue set approved_at_utc = '2026-12-22 10:00:00'")
    soc = Soc()
    run(cur, soc)
    assert [m["source_post_id"] for m in soc.manifests] == ["early", "late"]


def test_text_changed_after_approval_is_refused_on_the_hash_and_the_row_says_so(q):
    db, cur = q
    add(db)
    approve(cur)
    db.execute("update post_queue set post_text = 'Gonzaga beat Kentucky 99-0.'")      # an edit after approval
    soc = Soc()
    out = run(cur, soc)
    r = row(db)
    assert out["results"]["p1"]["status"] == "refused" and r["publish_status"] == "refused"
    assert "approved_text_sha256" in r["publish_error"] and r["published_at_utc"] is None
    assert run(cur, soc)["due"] == 0                                      # a refusal on the hash waits for Marc: it is not retried every ten minutes


def test_live_false_means_only_dry_runs_and_each_is_made_once(q):
    db, cur = q
    add(db)
    approve(cur)
    soc = Soc()
    out = run(cur, soc, live=False)
    assert out["results"]["p1"]["status"] == "dry_run" and soc.manifests[0]["dry_run"] is True
    r = row(db)
    assert r["publish_status"] == "dry_run" and r["platform_post_id"] is None and json.loads(r["publish_manifest"])["text"] == TEXT
    assert run(cur, soc, live=False)["due"] == 0                          # not repeated every ten minutes
    assert db.execute("select outcome from agent_action_log where action = 'publish'").fetchall() == [("published_to_sandbox",)]
    again = run(cur, soc, live=True)                                      # after the switch is flipped the dry-run post is sent for real
    assert again["results"]["p1"]["status"] == "published" and soc.manifests[-1]["dry_run"] is False


@pytest.mark.parametrize("reason", ["live posting is switched off: set X_PUBLISH_ENABLED=1 in .env to allow it",
                                    "daily cap reached (8 of 8 posts today, Pacific day); retry after 2026-12-23 00:00 PST",
                                    "minimum gap of 30 minutes between posts; retry after 2026-12-22 12:30 PST"])
def test_switch_cap_and_gap_are_waiting_not_failures_and_stop_the_pass(q, reason):
    db, cur = q
    add(db, "a"), add(db, "b")
    approve(cur, "a"), approve(cur, "b")
    soc = Soc("refused", reason)
    out = run(cur, soc)
    assert row(db, "a")["publish_status"] == "waiting" and len(soc.manifests) == 1        # b is not tried: the same reason blocks it
    assert db.execute("select count(*) from agent_action_log where action = 'publish'").fetchone() == (0,)
    soc.status = "published"
    run(cur, soc)
    assert row(db, "a")["publish_status"] == "published"


def test_outcome_unknown_is_never_sent_again_and_alerts(q):
    db, cur = q
    add(db)
    approve(cur)
    soc, alerts = Soc("outcome_unknown", "no answer from X"), []
    run(cur, soc, alerts=alerts)
    assert row(db)["publish_status"] == "outcome_unknown" and len(alerts) == 1 and "may be live" in alerts[0]
    assert run(cur, soc)["due"] == 0 and len(soc.manifests) == 1


def test_a_failure_is_retried_next_run(q):
    db, cur = q
    add(db)
    approve(cur)
    soc = Soc("failed", "X said no")
    run(cur, soc)
    assert row(db)["publish_status"] == "failed" and row(db)["publish_error"] == "X said no"
    soc.status = "published"
    assert run(cur, soc)["results"]["p1"]["status"] == "published"


def test_unreadable_answer_after_a_live_request_is_unknown_not_failed():
    bad = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "Traceback...\n", "boom")      # noqa: E731
    live = publish.manifest({"post_id": "p", "post_text": "t", "approved_text_sha256": "h", "approved_at_utc": NOW, "images": []}, cfg(True))
    assert publish.call_soc(live, cfg(True), bad)[1]["status"] == "outcome_unknown"
    dry = {**live, "dry_run": True}
    assert publish.call_soc(dry, cfg(False), bad)[1]["status"] == "failed"


def test_approval_pins_the_exact_text_and_the_time(q):
    db, cur = q
    add(db, text="Exact  text, two spaces.")
    approve(cur)
    r = row(db)
    assert r["approved_text_sha256"] == publish.sha256_text("Exact  text, two spaces.") and r["approved_at_utc"] and r["review_status"] == "approved"


def test_approving_changes_nothing_when_the_text_moved_between_reading_and_approving(q):
    db, cur = q
    add(db)
    cur.execute(queries.approve_post(DB, OPS), (NOW, "x", "p1", "a different text"))
    assert cur.rowcount == 0 and row(db)["review_status"] == "ready_for_review"


def test_the_manifest_has_absolute_images_the_hash_the_switch_and_no_token(q):
    db, cur = q
    add(db, images=json.dumps([{"path": "data/posts/p1.png", "sha256": "s"}]))
    approve(cur)
    cur.execute(queries.due_posts(DB, OPS), (0, NOW))
    man = publish.manifest(dict(zip(("post_id", "series", "post_text", "approved_text_sha256", "approved_at_utc", "images"), cur.fetchall()[0])), cfg(False))
    assert man["images"] == [str(publish.REPO / "data/posts/p1.png")] and man["dry_run"] is True
    assert man["source"] == "cbb" and man["source_post_id"] == "p1" and man["approved_text_sha256"] == publish.sha256_text(TEXT)
    assert not any(k in json.dumps(man).lower() for k in ("token", "secret", "bearer", "password"))


@pytest.mark.parametrize("series, period, posted, expected", [
    ("digest", "date:2026-12-21", "2026-12-22 12:00:00", "2026-12-22 16:00:00"),            # 8 AM Pacific today (PST = UTC-8)
    ("upcoming", "game_week:2026-12-19", "2026-12-20 20:00:00", "2026-12-20 17:00:00"),     # Sunday 9 AM
    ("leaders", "game_week:2026-12-19", "2026-12-20 20:00:00", "2026-12-20 17:00:00"),
    ("slate", "friday:2026-12-18", "2026-12-18 12:00:00", "2026-12-18 17:00:00"),           # Friday 9 AM
    ("movers", "poll_week:2026-12-21", "2026-12-21 22:00:00", "2026-12-22 01:00:00"),       # Monday 5 PM
    ("saturday_live", "hour:2026-12-26-10", "2026-12-26 18:00:00", "2026-12-26 18:00:00"),   # as soon as approved
])
def test_each_series_publishes_at_its_configured_pacific_time(series, period, posted, expected):
    got = publish.publish_at(series, CFG, period, datetime.fromisoformat(posted))
    assert got == datetime.fromisoformat(expected)


def test_a_pacific_summer_time_publish_time_is_utc_minus_seven():
    assert publish.publish_at("digest", CFG, "date:2027-06-14", datetime(2027, 6, 15, 11)) == datetime(2027, 6, 15, 15)


def test_the_run_log_key_of_the_publish_dag_is_its_ten_minute_slot():
    from cbb.airflow_common import interval_key
    assert interval_key("cbb_publish", "2026-12-22", datetime(2026, 12, 22, 20, 10, 3)) == "2026-12-22T20:10:00Z"
