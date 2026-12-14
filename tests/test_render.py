"""R-044: every graphic is rebuilt from fixture rows and shows the rows' own numbers (AG-09), and a rejected post frees its
weekly slot."""
import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from cbb import queries, render
from cbb.config import load_config
from cbb.mcp import data
from cbb.render import movers, standouts
from cbb.render.leaders import cell
from cbb.render.style import clock

FIXTURES = Path(__file__).resolve().parents[1] / "agent" / "fixtures"
CFG = load_config()
STORE = data.FixtureStore(FIXTURES)
AS_OF = date.fromisoformat(STORE.meta["frozen_at_utc"][:10])


def draw(series, cited=()):
    extra = STORE.rows(data.EXTRA[series]) if series in data.EXTRA else []
    images = render.render(series, STORE.rows(data.SERIES[series]), extra, list(cited), AS_OF, CFG)
    assert images and all(i.png.startswith(b"\x89PNG") for i in images)
    for image in images:
        assert any("Data: CollegeBasketballData.com" in t and "As of" in t for t in image.texts)
    return images


def test_upcoming_table_holds_the_top_rows_numbers():
    texts = draw("upcoming")[0].texts
    top = sorted(STORE.rows("mart_upcoming_games"), key=lambda r: r["score_rank"])[: CFG["content"]["upcoming"]["top_n"]]
    for r in top:
        assert any(t.endswith(r["home_team"]) for t in texts) and any(t.endswith(r["away_team"]) for t in texts)
        assert f"{r['away_net_rating']:+.1f}" in texts and f"{r['home_net_rating']:+.1f}" in texts
        assert clock(r["tipoff_local"], r["start_time_tbd"]) + " ET" in texts
    assert texts.count("no line yet") == sum(not r["has_line"] for r in top)


def test_leaders_table_cells_equal_the_rows():
    rows = STORE.rows("mart_stat_leaders")
    lead = next(r for r in rows if r["category"] == "assists_per_game" and r["leader_rank"] == 1)
    texts = draw("leaders", [lead["id"]])[0].texts
    start = texts.index(lead["player_name"])                       # the player's row, in column order after the name
    assert texts[start - 1] == "1"
    assert texts[start + 1 : start + 10] == [lead["team"], str(lead["games"])] + [
        cell(k, lead[k]) for k in ("mpg", "ppg", "rpg", "apg", "threes_pg", "fg_pct", "ts_pct")]
    assert not any("Rebounds per game" in t for t in texts)        # only the category the post cites


def test_slate_has_one_chart_a_day_with_every_game_on_it():
    rows = STORE.rows("mart_weekend_slate")
    images = draw("slate")
    days = sorted({r["game_date_local"] for r in rows if r["game_date_local"] >= AS_OF.isoformat()})
    assert len(images) == len(days)
    for day, image in zip(days, images):
        games = [r for r in rows if r["game_date_local"] == day]
        assert any(f"({len(games)} games)" in t for t in image.texts)
        for r in games:
            assert any(r["home_team"] in t for t in image.texts), r["home_team"]
            if not r["start_time_tbd"]:
                assert any(t.startswith(clock(r["tipoff_local"])) and t.endswith(r["away_team"]) for t in image.texts), r["away_team"]


def test_standouts_lines_are_the_players_game_logs():
    rows, logs = STORE.rows("mart_standout_games"), STORE.rows("mart_standout_game_logs")
    shown = standouts.players_shown(rows, [], CFG["agent"]["graphic"]["standouts_panels"])
    image = draw("standouts")[0]
    want = [[float(g["points"]) for g in sorted((g for g in logs if g["candidate_id"] == p["id"]),
                                                key=lambda g: (g["game_date_local"], g["game_id"]))] for p in shown]
    assert image.lines == want
    for p in shown:
        assert f"{p['points']} points vs. {p['opponent']}; averaged {p['season_avg_before']:.1f} before" in image.texts


def test_movers_show_each_teams_results_and_start_with_the_cited_one():
    rows, results = STORE.rows("mart_ranking_movers"), STORE.rows("mart_ranking_mover_results")
    cited = results[0]["id"]                                       # a post citing a result puts that team first
    texts = draw("movers", [cited])[0].texts
    shown = movers.movers_shown(rows, [cited], CFG["agent"]["graphic"]["movers_rows"])
    assert shown[0]["id"] == results[0]["mover_id"]
    for m in shown:
        assert m["team"] in texts and movers.headline(m)[1] in texts
        for g in (g for g in results if g["mover_id"] == m["id"]):
            line = next(t for t in texts if t == movers.result_line(g))
            assert f"{g['team_score']}–{g['opponent_score']}" in line and g["opponent"] in line and line.startswith(g["result"])


def test_a_rejected_post_frees_its_weekly_slot():
    """The queue's real insert statement, run in SQLite: one live post per hash, and a rejected one does not count."""
    db = sqlite3.connect(":memory:")
    db.create_function("parse_json", 1, lambda s: s)
    db.execute("create table q (post_id, run_id, series, platform, post_text, post_len, scheduled_for_utc, embargo_until_utc, "
               "review_status, content_hash, source_rows, images)")
    sql = queries.insert_post("DB", "OPS").replace("DB.OPS.post_queue", "q").replace("%s", "?")
    assert "?" in sql and "post_queue" not in sql

    def insert(post_id):
        values = (post_id, "run", "slate", "x", "text", 4, "2026-12-19", "2026-12-19", "ready_for_review", "hash", "[]", "[]", "hash")
        return db.execute(sql, values).rowcount

    assert (insert("a"), insert("b")) == (1, 0)
    db.execute("update q set review_status = 'rejected' where post_id = 'a'")
    assert (insert("c"), insert("d")) == (1, 0)
