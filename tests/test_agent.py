"""R-010: the MCP server's four tools, its allowlist and footnote validator, and the agent's five steps (no network)."""
import asyncio
import json
from pathlib import Path

import pytest
from mcp import Client

from cbb.agent import run
from cbb.agent.draft import NoDraft
from cbb.config import load_config
from cbb.mcp import data, server
from cbb.mcp.service import Tools
from cbb.mcp.validator import validate_post

FIXTURES = Path(__file__).resolve().parents[1] / "agent" / "fixtures"
CFG = load_config()
ROW = {"id": "1", "game_id": 1, "home_team": "A", "away_team": "B", "home_ap_rank": 5, "consensus_spread": -3.5,
       "spread_points": 3.5, "has_line": True, "game_date_local": "2026-12-19", "tipoff_local": "2026-12-19T15:00:00",
       "matchup_score": 80.0}


def note(stat, value):
    return {"id": "1", "stat": stat, "value": value}


def test_a_fully_footnoted_post_passes():
    text = "No. 5 A hosts B on Dec. 19 at 3 p.m. ET, favored by 3.5."
    notes = [note("home_ap_rank", "5"), note("game_date_local", "2026-12-19"), note("tipoff_local", "2026-12-19T15:00:00"),
             note("spread_points", "3.5")]
    assert validate_post(text, notes, {"1": ROW}, 280) == []


def test_validator_rejects_a_number_with_no_footnote():
    reasons = validate_post("No. 5 A hosts B and wins by 12.", [note("home_ap_rank", "5")], {"1": ROW}, 280)
    assert any("'12'" in r for r in reasons), reasons


def test_validator_rejects_a_footnote_that_does_not_match_the_mart():
    reasons = validate_post("No. 4 A hosts B.", [note("home_ap_rank", "4")], {"1": ROW}, 280)
    assert any("the mart has 5" in r for r in reasons), reasons


@pytest.mark.parametrize("text, expect", [
    ("No. 5 A hosts B on Nov. 19.", "Nov 19"),                                  # right day, wrong month
    ("No. 5 A hosts B at 3 a.m.", "'3'"),                                       # wrong half of the day
    ("No. 5 A is on a five-game run.", "digits"),
    ("A hosts B in an unbeaten showdown.", "no mart column"),
])
def test_validator_rejects_other_untraceable_claims(text, expect):
    notes = [note("home_ap_rank", "5"), note("game_date_local", "2026-12-19"), note("tipoff_local", "2026-12-19T15:00:00")]
    assert any(expect in r for r in validate_post(text, notes, {"1": ROW}, 280))


def test_validator_wants_no_line_said_and_a_rank_behind_a_superlative():
    row = {**ROW, "has_line": False, "consensus_total": 140.5}
    assert any("no line yet" in r for r in validate_post("No. 5 A hosts B.", [note("home_ap_rank", "5")], {"1": row}, 280))
    assert validate_post("No. 5 A hosts B. No line yet.", [note("home_ap_rank", "5")], {"1": row}, 280) == []
    assert any("superlative" in r for r in validate_post("The best game: B at A, total 140.5. No line yet.",
                                                          [note("consensus_total", "140.5")], {"1": row}, 280))


def test_validator_rejects_at_for_a_neutral_site_game():
    row = {**ROW, "neutral_site": True}
    notes = [note("home_ap_rank", "5")]
    for text in ("B at No. 5 A.", "No. 5 A hosts B.", "B visits A, No. 5."):
        assert any("neutral site" in r for r in validate_post(text, notes, {"1": row}, 280)), text
    assert validate_post("B vs. No. 5 A.", notes, {"1": row}, 280) == []
    assert validate_post("B at No. 5 A.", notes, {"1": {**ROW, "neutral_site": False}}, 280) == []


def test_a_channel_name_from_the_row_is_not_a_number_to_footnote():
    row = {**ROW, "where_to_watch": "ESPN2"}
    notes = [note("home_ap_rank", "5")]
    assert validate_post("No. 5 A plays B on ESPN2.", notes, {"1": row}, 280) == []
    assert any("'1'" in r for r in validate_post("No. 5 A plays B on FS1.", notes, {"1": row}, 280))     # not this game's channel


def test_tool_list_is_exactly_these_four():
    async def names():
        async with Client(server.server) as client:
            return sorted(t.name for t in (await client.list_tools()).tools)
    assert asyncio.run(names()) == ["gate_status", "get_candidates", "log_action", "queue_post"]


def test_any_other_table_is_refused():
    for name in ("fct_game", "mart_validated_games", "post_queue", "raw_games", "information_schema.tables"):
        with pytest.raises(data.TableNotAllowed):
            data.allowed_table(name)
        with pytest.raises(data.TableNotAllowed):
            Tools(data.FixtureStore(FIXTURES), CFG, "t").get_candidates(name)


class Spy(data.FixtureStore):
    def __init__(self):
        super().__init__(FIXTURES)
        self.posts, self.actions = [], []

    def insert_post(self, post):
        new = post["content_hash"] not in {p["content_hash"] for p in self.posts}
        self.posts += [post] if new else []
        return new

    def insert_action(self, action):
        self.actions.append(action)


def good_post(tools):
    top = tools.get_candidates("leaders")["candidates"][0]
    return {"post_text": f"{top['player_name']} leads with {top['value']} per game.",
            "footnotes": [{"id": top["id"], "stat": "value", "value": str(top["value"])},
                          {"id": top["id"], "stat": "leader_rank", "value": "1"}], "stories": [{"id": top["id"], "why": "leader"}]}


def test_a_second_post_for_the_same_series_and_week_is_not_queued():
    store = Spy()
    tools = Tools(store, CFG, "t")
    d = good_post(tools)
    first = tools.queue_post("leaders", "x", d["post_text"], d["footnotes"], "2026-12-17T02:00:00Z")
    again = tools.queue_post("leaders", "x", d["post_text"] + " Worth a look.", d["footnotes"], "2026-12-18T02:00:00Z")
    assert (first["status"], again["status"], len(store.posts)) == ("queued", "duplicate", 1)


class FakeDrafter:
    tokens_in, tokens_out = 10, 20

    def __init__(self, drafts):
        self.drafts, self.reasons = list(drafts), []

    def first(self, request):
        return self.drafts.pop(0)

    def redraft(self, reasons):
        self.reasons.append(reasons)
        if not self.drafts:
            raise NoDraft("nothing left")
        return self.drafts.pop(0)


def run_with(store, drafter, max_quarantine_pct=None, monkeypatch=None):
    monkeypatch.setattr(server, "_tools", Tools(store, CFG, "t", max_quarantine_pct))

    async def go():
        async with Client(server.server) as client:
            return await run.run_series(client, lambda system: drafter, "leaders", CFG, "2026-12-17T02:00:00Z")
    return asyncio.run(go())


def test_a_blocked_gate_logs_the_skip_and_never_calls_claude(monkeypatch):
    store, drafter = Spy(), FakeDrafter([])
    out = run_with(store, drafter, max_quarantine_pct=0.0, monkeypatch=monkeypatch)
    assert out["outcome"] == "skipped_data_quality" and out["decision"]["rule"] == "quarantine_share_over_limit"
    assert store.posts == [] and [a["outcome"] for a in store.actions] == ["skipped_data_quality"]
    good = good_post(Tools(store, CFG, "t"))                      # a post that would pass every other check
    refused = Tools(store, CFG, "t", 0.0).queue_post("leaders", "x", good["post_text"], good["footnotes"], "2026-12-17T02:00:00Z")
    assert refused["status"] == "rejected" and "gate is blocked" in refused["reasons"][0] and store.posts == []


def test_the_override_cannot_loosen_the_gate():
    assert Tools(Spy(), CFG, "t", 99.0).max_quarantine_pct == CFG["dq"]["max_quarantined_share_pct"]


def test_a_rejected_draft_is_redrafted_at_most_twice(monkeypatch):
    store = Spy()
    bad = {"post_text": "A player scored 999.", "footnotes": [], "stories": []}
    out = run_with(store, FakeDrafter([bad, bad, bad]), monkeypatch=monkeypatch)
    assert out["outcome"] == "rejected_by_validator"
    assert len(out["evidence"]["rejections"]) == 1 + CFG["agent"]["max_redrafts"] and store.posts == []
    ok = run_with(store, FakeDrafter([bad, good_post(Tools(store, CFG, "t"))]), monkeypatch=monkeypatch)
    assert ok["outcome"] == "queued" and ok["decision"]["attempts"] == 2


def test_schedule_covers_every_series_on_a_day_the_cron_runs():
    days = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
    cron_days = {int(d) for d in CFG["agent"]["schedule_cron_utc"].split()[-1].split(",")}
    assert set(CFG["agent"]["series_days_utc"]) == set(data.SERIES)
    assert {days.index(d) for d in CFG["agent"]["series_days_utc"].values()} <= cron_days
