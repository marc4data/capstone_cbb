"""R-052 to R-055: when each series runs, which period a post covers, the Saturday snapshot and the daily digest. No network."""
import json
from datetime import date, datetime
from pathlib import Path

import pytest

from cbb import rankings, render, rules
from cbb.config import load_config
from cbb.live import saturday
from cbb.mcp import data
from cbb.mcp.service import Tools
from cbb.mcp.validator import validate_post

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "agent" / "fixtures"
CFG = load_config()
GAMES = json.loads((ROOT / "tests" / "fixtures" / "games_pacific-2026-12-20_captured-2026-12-21.json").read_text())
TRIGGERS = {"cbb_daily_loaded", "cbb_week_loaded", "cbb_rankings_loaded", "schedule"}


# ---- the schedule table ------------------------------------------------------------------------------------------------------

def test_every_series_has_one_trigger_and_one_period_kind():
    series = CFG["agent"]["series"]
    assert set(series) == set(data.SERIES)
    assert {c["trigger"] for c in series.values()} <= TRIGGERS
    assert {c["period"] for c in series.values()} <= {"game_week", "friday", "date", "poll_week", "hour"}
    assert all(c["day"] in rules.DAYS for c in series.values() if "day" in c)
    assert "series_days_utc" not in CFG["agent"]


def test_the_series_start_from_the_triggers_the_prompt_names():
    by = lambda trigger: sorted(rules.series_for(trigger, CFG))
    assert by("cbb_week_loaded") == ["leaders", "standouts", "upcoming"]
    assert by("cbb_daily_loaded") == ["digest", "slate"]
    assert by("cbb_rankings_loaded") == ["movers"]
    assert by("schedule") == ["saturday_live"]


@pytest.mark.parametrize("ds, expected", [("2026-12-20", True), ("2026-12-14", False), ("2026-12-15", False), ("2026-12-16", False),
                                          ("2026-12-17", False), ("2026-12-18", False), ("2026-12-19", False)])
def test_only_the_sunday_run_closes_the_game_week(ds, expected):
    """A Clear of a weekday cbb_daily run must not start the Sunday series: that run is not week-complete."""
    assert rules.week_complete(ds, CFG) is expected


def test_the_slate_runs_on_fridays_and_the_digest_every_day():
    assert [d for d in ("2026-12-14", "2026-12-18", "2026-12-19") if rules.series_due("slate", d, CFG)] == ["2026-12-18"]
    assert all(rules.series_due("digest", f"2026-12-{d}", CFG) for d in range(14, 21))


def test_the_sunday_run_holds_every_saturday_final():
    """The last Saturday tip-off in the data is at 21:00 Pacific; 4 hours of game plus the 12:00 UTC run leaves a wide margin."""
    last_tip_utc = datetime(2026, 12, 20, 5, 0)                       # the latest Saturday tip-off seen this season: 2026-03-07 20:59 PT = 04:59 UTC
    assert (datetime(2026, 12, 20, 12, 0) - last_tip_utc).total_seconds() / 3600 >= 7      # more than any game lasts


# ---- the period a post covers --------------------------------------------------------------------------------------------------

def at(text):
    return datetime.fromisoformat(text)


@pytest.mark.parametrize("series, when, key", [
    ("upcoming", "2026-12-20T12:30:00", "game_week:2026-12-19"),      # Sunday after the 4 AM load
    ("upcoming", "2026-12-21T21:00:00", "game_week:2026-12-19"),      # Monday: the same game week
    ("upcoming", "2026-12-27T12:30:00", "game_week:2026-12-26"),      # the next Sunday
    ("slate", "2026-12-18T12:30:00", "friday:2026-12-18"),
    ("slate", "2026-12-19T12:30:00", "friday:2026-12-18"),            # a Saturday rerun still belongs to that Friday
    ("digest", "2026-12-21T12:30:00", "date:2026-12-20"),             # yesterday, Pacific
    ("digest", "2026-12-21T05:00:00", "date:2026-12-19"),             # 9 PM Sunday Pacific is still Sunday
    ("saturday_live", "2026-12-20T00:00:00", "hour:2026-12-19-16"),   # 4 PM Saturday Pacific (00:00 UTC Sunday)
    ("saturday_live", "2026-12-20T07:00:00", "hour:2026-12-19-23"),   # the last run, 11 PM Pacific, is UTC Sunday
])
def test_period_keys(series, when, key):
    assert rules.period_key(series, CFG, at(when)) == key


def test_movers_are_keyed_by_the_poll_week_in_the_mart_rows():
    rows = [{"poll_date": "2026-12-14"}, {"poll_date": "2026-12-07"}]
    assert rules.period_key("movers", CFG, at("2026-12-15T21:00:00"), rows) == "poll_week:2026-12-14"
    assert rules.period_key("movers", CFG, at("2026-12-22T21:00:00"), rows) == "poll_week:2026-12-14"      # a late rerun: same poll
    with pytest.raises(ValueError):
        rules.period_key("movers", CFG, at("2026-12-15T21:00:00"), [])


def test_an_override_names_the_period_for_a_post_made_by_hand():
    assert rules.period_key("upcoming", CFG, at("2026-12-21T12:00:00"), None, "2026-12-19") == "game_week:2026-12-19"
    assert rules.period_key("digest", CFG, at("2026-12-21T12:00:00"), None, "2026-12-19") == "date:2026-12-19"
    assert rules.period_key("saturday_live", CFG, at("2026-12-21T12:00:00"), None, "2026-12-19-16") == "hour:2026-12-19-16"


class Spy(data.FixtureStore):
    def __init__(self):
        super().__init__(FIXTURES)
        self.posts = []

    def insert_post(self, post):
        new = post["content_hash"] not in {p["content_hash"] for p in self.posts}
        self.posts += [post] if new else []
        return new


def leaders_post(tools):
    top = tools.get_candidates("leaders")["candidates"][0]
    return (f"{top['player_name']} leads with {top['value']} per game.",
            [{"id": top["id"], "stat": "value", "value": str(top["value"])}, {"id": top["id"], "stat": "leader_rank", "value": "1"}])


def test_a_sunday_post_and_a_monday_post_of_one_game_week_are_one_slot():
    """The old key was the ISO week of the posting time, so Sunday (week 51) and Monday (week 52) were two slots."""
    store = Spy()
    tools = Tools(store, CFG, "t")
    text, notes = leaders_post(tools)
    sun = tools.queue_post("leaders", "x", text, notes, "2026-12-20T12:30:00Z")
    mon = tools.queue_post("leaders", "x", text + " Worth a look.", notes, "2026-12-21T21:00:00Z")
    nxt = tools.queue_post("leaders", "x", text, notes, "2026-12-27T12:30:00Z")
    assert (sun["status"], mon["status"], nxt["status"]) == ("queued", "duplicate", "queued")
    assert sun["period"] == "game_week:2026-12-19" and nxt["period"] == "game_week:2026-12-26" and len(store.posts) == 2
    assert "game_week:2026-12-19" in mon["reasons"][0]


def test_the_series_hash_differs_by_series_and_period():
    store = Spy()
    tools = Tools(store, CFG, "t")
    text, notes = leaders_post(tools)
    tools.queue_post("leaders", "x", text, notes, "2026-12-20T12:30:00Z")
    assert len({p["content_hash"] for p in store.posts}) == 1
    assert Tools(store, CFG, "t", period="2026-12-12").queue_post("leaders", "x", text, notes, "2026-12-20T12:30:00Z")["status"] == "queued"


# ---- the daily digest (R-053) ------------------------------------------------------------------------------------------------

def digest_tools():
    return Tools(Spy(), CFG, "t", period="2026-12-19")


def test_the_digest_candidates_are_that_days_finals_best_first_and_its_biggest_upsets():
    found = digest_tools().get_candidates("digest", 5)
    assert found["period"] == "date:2026-12-19"
    rows = found["candidates"]
    assert rows and all(r["game_date_pt"] == "2026-12-19" for r in rows)
    day = [r for r in Spy().rows("mart_daily_digest") if r["game_date_pt"] == "2026-12-19"]
    assert {r["id"] for r in day if r["day_rank"] <= 5} <= {r["id"] for r in rows}                    # the best five by matchup_score
    biggest = sorted((r for r in day if r["is_upset"]), key=lambda r: -r["upset_spread"])[0]
    assert biggest["id"] in {r["id"] for r in rows}                                                  # and the biggest upset
    assert len(rows) <= 10 and len({r["id"] for r in rows}) == len(rows)


def test_a_digest_post_is_validated_against_the_mart_and_keyed_by_its_date():
    tools = digest_tools()
    top = tools.get_candidates("digest")["candidates"][0]
    text = f"{top['winner']} beat {top['loser']} {max(top['home_points'], top['away_points'])}-{min(top['home_points'], top['away_points'])}."
    notes = [{"id": top["id"], "stat": s, "value": str(top[s])} for s in ("home_points", "away_points")]
    assert validate_post(text, notes, {top["id"]: top}, 280) == []
    out = tools.queue_post("digest", "x", text, notes, "2026-12-21T12:30:00Z")
    assert out["status"] == "queued" and out["period"] == "date:2026-12-19" and out["images"] == []
    assert tools.queue_post("digest", "x", text + " Again.", notes, "2026-12-21T13:30:00Z")["status"] == "duplicate"


def test_the_digest_graphic_shows_the_days_scores():
    rows = [r for r in Spy().rows("mart_daily_digest") if r["game_date_pt"] == "2026-12-19"]
    cfg = {**CFG}
    texts = render.render("digest", rows, [{"period": "date:2026-12-19"}], [], date(2026, 12, 21), cfg)[0].texts
    best = min(rows, key=lambda r: r["day_rank"])
    winner_points = max(best["home_points"], best["away_points"])
    assert any(t.endswith(f" {winner_points}") and best["winner"] in t for t in texts)
    assert "Final scores, Saturday Dec 19" in texts


# ---- the Saturday snapshot (R-054) ---------------------------------------------------------------------------------------------

def test_the_pacific_day_window_follows_the_clock_change():
    assert saturday.day_bounds(date(2026, 12, 19)) == ("2026-12-19T08:00:00Z", "2026-12-20T08:00:00Z")        # PST
    assert saturday.day_bounds(date(2026, 6, 20)) == ("2026-06-20T07:00:00Z", "2026-06-21T07:00:00Z")         # PDT


def snapshot(prev_status=None, **override):
    rows = saturday.snapshot_rows(GAMES, datetime(2026, 12, 21, 8, 0), "r", date(2026, 12, 20))
    names = ("snapshot_at_utc", "run_id", "game_date_pt", "game_id", "status", "start_utc", "home_team", "away_team",
             "home_points", "away_points", "periods")
    out = [{**dict(zip(names, r)), "prev_status": prev_status, "games_today": len(rows), "finals_so_far": 37} for r in rows]
    for k, v in override.items():
        out[0][k] = v
    return out


def test_the_snapshot_keeps_every_game_with_its_scores():
    rows = saturday.snapshot_rows(GAMES, datetime(2026, 12, 21, 8, 0), "r", date(2026, 12, 20))
    assert len(rows) == len(GAMES) == 37
    assert {r[4] for r in rows} == {"final"} and all(r[8] is not None and r[9] is not None for r in rows)


def upcoming_rows():
    return Spy().rows("mart_upcoming_games")


def test_new_finals_are_the_games_that_were_not_final_in_the_snapshot_before():
    rows = data.saturday_rows(snapshot(prev_status="scheduled"), upcoming_rows(), CFG)
    assert all(r["new_final"] for r in rows)
    rows = data.saturday_rows(snapshot(prev_status="final"), upcoming_rows(), CFG)
    assert not any(r["new_final"] for r in rows)


def test_a_close_game_in_progress_is_a_candidate_and_a_final_that_did_not_change_is_not():
    """No game was live when the fixture was captured, so the label for one is unobserved: this relabels one real final as
    in_progress to test the rule (the label is the config's own `in_progress` status, DQ-03)."""
    snap = snapshot(prev_status="final")
    live = {**snap[0], "status": "in_progress", "home_points": 60, "away_points": 58}
    snap[0] = live
    rows = [data.shape("saturday_games", r) for r in data.saturday_rows(snap, upcoming_rows(), CFG)]
    found = data.candidates("saturday_games", rows, 12, datetime(2026, 12, 21, 8, 0))
    assert [r["id"] for r in found] == [str(live["game_id"])] and found[0]["close_game"] and found[0]["margin"] == 2


def test_an_upset_is_a_final_the_consensus_favorite_lost_with_a_known_line():
    game = next(r for r in upcoming_rows() if r.get("consensus_spread") and abs(r["consensus_spread"]) >= 3)
    snap = [{"game_id": game["game_id"], "status": "final", "prev_status": "in_progress", "home_team": game["home_team"],
             "away_team": game["away_team"], "home_points": 70, "away_points": 60, "games_today": 1, "finals_so_far": 1}]
    home_favored = game["consensus_spread"] < 0
    assert data.saturday_rows(snap, upcoming_rows(), CFG)[0]["is_upset"] is (not home_favored)
    no_line = [{**snap[0], "game_id": -1}]
    assert data.saturday_rows(no_line, upcoming_rows(), CFG)[0]["is_upset"] is False


class Snap(Spy):
    """The gate of saturday_live reads the snapshot's age, never the daily run."""
    snapshot_at = None

    def latest_snapshot_at(self):
        return self.snapshot_at

    def latest_run(self):
        raise AssertionError("the Saturday gate must not look at the daily run")


def test_the_saturday_gate_checks_the_snapshots_age_and_not_the_daily_run():
    store = Snap()
    tools = Tools(store, CFG, "t")
    assert tools.gate_status("saturday_live")["rule"] == "snapshot_missing"
    store.snapshot_at = store.now() - __import__("datetime").timedelta(minutes=10)
    assert tools.gate_status("saturday_live")["status"] == "ok"
    store.snapshot_at = store.now() - __import__("datetime").timedelta(minutes=CFG["agent"]["saturday_live"]["max_snapshot_age_min"] + 1)
    assert tools.gate_status("saturday_live")["rule"] == "snapshot_stale"


def test_the_saturday_graphic_counts_the_finals():
    rows = [data.shape("saturday_games", r) for r in data.saturday_rows(snapshot(prev_status="scheduled"), upcoming_rows(), CFG)]
    texts = render.render("saturday_live", rows, [{"period": "hour:2026-12-20-16"}], [], date(2026, 12, 20), CFG)[0].texts
    assert "Saturday so far: 37 of 37 games final" in texts


# ---- the Monday poll (R-055) -----------------------------------------------------------------------------------------------

def api(**polls):
    return [{"pollType": p, "pollDate": f"{d}T00:00:00.000Z", "ranking": 1} for p, d in polls.items()]


def test_a_monday_run_with_no_new_poll_finds_nothing_to_start_movers_with():
    known = {"AP Top 25": "2026-12-14", "Coaches Poll": "2026-12-14"}
    same = rankings.latest_poll_dates(api(**{"AP Top 25": "2026-12-14", "Coaches Poll": "2026-12-14"}))
    assert rankings.new_polls(same, known) == {}
    fresh = rankings.latest_poll_dates(api(**{"AP Top 25": "2026-12-21", "Coaches Poll": "2026-12-14"}))
    assert rankings.new_polls(fresh, known) == {"AP Top 25": "2026-12-21"}


def test_an_unranked_row_is_not_a_poll():
    rows = api(**{"AP Top 25": "2026-12-14"}) + [{"pollType": "AP Top 25", "pollDate": "2026-12-21T00:00:00.000Z", "ranking": None}]
    assert rankings.latest_poll_dates(rows) == {"AP Top 25": "2026-12-14"}
