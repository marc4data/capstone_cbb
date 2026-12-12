"""First-pass exploration: call every CBBD GET endpoint once and keep a real sample + shape summary.

Everything goes through CbbdClient (logged, budget-guarded). Samples are real API responses saved under
explore/samples/ (git-ignored). Usage: python scripts/explore_endpoints.py [--run-id explore-002]
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cbbd_client import ROOT, make_client  # noqa: E402

from cbb.api import ApiError, BudgetExceeded  # noqa: E402

SEASON = 2026
WINDOW = {"startDateRange": "2026-03-12T00:00:00Z", "endDateRange": "2026-03-14T00:00:00Z"}
TEAM = "Duke"
KEEP_ROWS = 100


def shape(rows):
    """Field name -> (type seen, null count) from a list of dict rows."""
    seen, nulls = {}, Counter()
    for row in rows:
        for key, value in row.items():
            seen.setdefault(key, type(value).__name__ if value is not None else None)
            if seen[key] is None and value is not None:
                seen[key] = type(value).__name__
            if value is None:
                nulls[key] += 1
    return {k: {"type": v, "null_in_sample": nulls[k]} for k, v in seen.items()}


def rows_of(data):
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)], len(data)
    if isinstance(data, dict):
        return [data], 1
    return [], 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="explore-002")
    args = ap.parse_args()
    client, log = make_client()
    out = ROOT / "explore" / "samples"
    out.mkdir(parents=True, exist_ok=True)
    ctx, results = {}, []

    def probe(name, endpoint, params=None, keep=None):
        try:
            data = client.get(endpoint, params, "adhoc", args.run_id)
        except ApiError as err:
            results.append({"name": name, "endpoint": endpoint, "params": params, "status": err.status, "rows": None})
            print(f"{name:34} status={err.status}")
            return None
        except BudgetExceeded as err:
            sys.exit(f"budget stop: {err}")
        rows, total = rows_of(data)
        (out / f"{name}.json").write_text(json.dumps(data if total <= KEEP_ROWS else data[:KEEP_ROWS], indent=1))
        results.append({"name": name, "endpoint": endpoint, "params": params, "status": 200, "rows": total,
                        "bytes": len(json.dumps(data)), "truncated": total > KEEP_ROWS, "fields": shape(rows[:500])})
        print(f"{name:34} rows={total:<7} fields={len(results[-1]['fields'])}")
        if keep:
            keep(data)
        return data

    # reference data
    probe("venues", "venues")
    probe("conferences", "conferences")
    probe("conferences_history", "conferences/history")
    probe("lines_providers", "lines/providers")
    probe("plays_types", "plays/types")
    probe("draft_teams", "draft/teams")
    probe("draft_positions", "draft/positions")
    probe("draft_picks", "draft/picks", {"year": 2025})
    probe("teams_directory", "teams/directory", {"season": SEASON})
    teams = probe("teams", "teams", {"season": SEASON})
    if teams:
        duke = next((t for t in teams if t.get("school") == TEAM or t.get("name") == TEAM), teams[0])
        ctx["team_id"] = duke.get("id")
    probe("teams_roster", "teams/roster", {"season": SEASON, "team": TEAM})
    if ctx.get("team_id") is not None:
        probe("team_season_overview", f"teams/{ctx['team_id']}/season/{SEASON}/overview")

    # games
    def keep_games(data):
        done = [g for g in data if str(g.get("status", "")).lower() in ("final", "completed", "played")] or data
        if done:
            ctx["game_id"] = done[0].get("id")
            ctx["tournament"] = next((g.get("tournament") for g in data if g.get("tournament")), None)
    probe("games", "games", {"season": SEASON, **WINDOW}, keep_games)
    probe("games_media", "games/media", {"season": SEASON, **WINDOW})
    probe("games_teams", "games/teams", {"season": SEASON, **WINDOW})

    def keep_players(data):
        for r in data:
            if r.get("athleteId") or r.get("playerId"):
                ctx["player_id"] = r.get("athleteId") or r.get("playerId")
                break
    probe("games_players", "games/players", {"season": SEASON, **WINDOW}, keep_players)
    probe("scoreboard", "scoreboard")

    # plays
    if ctx.get("game_id"):
        probe("plays_game", "plays/game/%s" % ctx["game_id"])
        probe("substitutions_game", "substitutions/game/%s" % ctx["game_id"])
        probe("lineups_game", "lineups/game/%s" % ctx["game_id"])
    probe("plays_date", "plays/date", {"date": "2026-03-13"})
    probe("plays_team", "plays/team", {"season": SEASON, "team": TEAM})
    if ctx.get("tournament"):
        probe("plays_tournament", "plays/tournament", {"tournament": ctx["tournament"], "season": SEASON})
    if ctx.get("player_id"):
        probe("plays_player", "plays/player/%s" % ctx["player_id"], {"season": SEASON})
        probe("substitutions_player", "substitutions/player/%s" % ctx["player_id"], {"season": SEASON})
    probe("substitutions_team", "substitutions/team", {"season": SEASON, "team": TEAM})
    probe("lineups_team", "lineups/team", {"season": SEASON, "team": TEAM})

    # stats, ratings, rankings, lines, recruiting
    probe("stats_team_season", "stats/team/season", {"season": SEASON})
    probe("stats_team_leaderboard", "stats/team/leaderboard", {"season": SEASON})
    probe("stats_team_shooting", "stats/team/shooting/season", {"season": SEASON})
    probe("stats_player_season", "stats/player/season", {"season": SEASON})
    probe("stats_player_shooting", "stats/player/shooting/season", {"season": SEASON})
    probe("ratings_srs", "ratings/srs", {"season": SEASON})
    probe("ratings_adjusted", "ratings/adjusted", {"season": SEASON})
    probe("ratings_elo", "ratings/elo", {"season": SEASON})
    probe("ratings_history", "ratings/history", {"season": SEASON, "team": TEAM})
    probe("rankings", "rankings", {"season": SEASON})
    probe("lines", "lines", {"season": SEASON, **WINDOW})
    probe("recruiting_players", "recruiting/players", {"year": SEASON})
    probe("recruiting_teams", "recruiting/teams", {"year": SEASON})
    probe("recruiting_portal", "recruiting/portal", {"year": SEASON})

    (ROOT / "explore" / "probe_results.json").write_text(json.dumps({"ctx": ctx, "results": results}, indent=1, default=str))
    ok = sum(1 for r in results if r["status"] == 200)
    print(f"\n{ok}/{len(results)} endpoints returned data; calls this month in our log: {log.month_to_date()}")
    print("ctx:", ctx)


main()
