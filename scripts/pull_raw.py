"""Pull raw CBBD data for chosen seasons to local files, resumable and budget-guarded.

Each unit (one API call, or a few for fallbacks) lands as explore/raw/<name>/<unit>.jsonl.gz. Every line carries
the FR-02 columns (_loaded_at_utc, _run_id, _source_endpoint, _request_params) plus the record exactly as returned.
A unit already in explore/raw/manifest.jsonl is skipped, so re-running adds nothing (FR-04).

  python scripts/pull_raw.py --plan                       count calls, make none
  python scripts/pull_raw.py --run-id pull-2025-2026-001  do it
"""
import argparse
import gzip
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from cbbd_client import ROOT, make_client  # noqa: E402

from cbb.api import ApiError, BudgetExceeded  # noqa: E402

log = logging.getLogger("pull_raw")
RAW = ROOT / "explore" / "raw"
MANIFEST = RAW / "manifest.jsonl"
ET = ZoneInfo("US/Eastern")
RESERVE = 20000     # calls to leave in the shared pool for football and live polling


# (name, endpoint, row cap per call). The API docs say "up to N games", but games/teams and games/players
# return two rows per game (one per team) and were seen stopping at exactly 3,000 and 1,000 ROWS, so the cap is
# compared with the number of rows returned.
CAPPED = [
    ("games", "games", 3000, "id"),
    ("games_media", "games/media", 3000, "gameId"),
    ("games_teams", "games/teams", 3000, "gameId"),
    ("lines", "lines", 3000, "gameId"),
    ("games_players", "games/players", 1000, "gameId"),
]


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


class Puller:
    def __init__(self, client, run_id, plan_only):
        self.client, self.run_id, self.plan_only = client, run_id, plan_only
        self.done = set()
        if MANIFEST.exists():
            self.done = {json.loads(l)["unit"] for l in MANIFEST.read_text().splitlines() if l.strip()}
        self.planned = 0
        self.made = 0
        self.data = {}          # name -> last response, for deriving later units
        self.split_units = set()  # truncated responses replaced by smaller windows

    def unit(self, name, key, endpoint, params=None, keep=False, fallback=None):
        unit = f"{name}/{key}"
        if unit in self.done:
            if keep or fallback:
                self.data[unit] = self._read(name, key)
            return self.data.get(unit)
        if self.plan_only and not keep:
            self.planned += 1
            return None                      # plan mode still fetches the lists later units depend on
        if not (self.plan_only and keep):
            self.planned += 1
        self.made += 1
        if self.made % 25 == 1:                              # /info consumes no calls
            pool = self.client.get("info", None, "backfill", self.run_id + "-info")
            if pool["remainingCalls"] < RESERVE:
                sys.exit(f"stopping: only {pool['remainingCalls']} calls left in the shared pool (reserve {RESERVE})")
        try:
            data = self.client.get(endpoint, params, "backfill", self.run_id)
        except ApiError as err:
            if err.status == 400 and fallback and "team or conference" in err.detail:
                log.info("%s needs team or conference; using the fallback", unit)
                return fallback()
            log.error("%s failed: status=%s %s", unit, err.status, err.detail[:200])
            self._manifest(unit, endpoint, params, None, err.status)
            return None
        self._write(name, key, endpoint, params, data)
        self.data[unit] = data
        return data

    def capped(self, name, endpoint, cap, idfield, season, tag, start, end, depth=0):
        """Fetch [start, end) and split it in half while a response reaches the endpoint's game cap.

        The API silently truncates at the cap (ordered by start date), so a response that reaches the cap
        is treated as incomplete: it is discarded from `done` and the window is split.
        """
        key = f"{tag}_{start[:13]}_{end[:13]}"
        params = {"season": season, "startDateRange": start, "endDateRange": end}
        data = self.unit(name, key, endpoint, params, keep=True)
        if data is None:
            return []
        games = len(data)                      # rows returned, compared with the cap (see CAPPED)
        if games < cap or depth >= 6:
            if games >= cap:
                log.error("%s still at the cap %d after splitting to %s..%s", name, cap, start, end)
            return data
        log.warning("%s %s..%s returned %d rows (cap %d): splitting", name, start, end, games, cap)
        mid = parse_iso(start) + (parse_iso(end) - parse_iso(start)) / 2
        mid = iso(mid.replace(minute=0, second=0, microsecond=0))
        self.split_units.add(f"{name}/{key}")
        return (self.capped(name, endpoint, cap, idfield, season, tag, start, mid, depth + 1)
                + self.capped(name, endpoint, cap, idfield, season, tag, mid, end, depth + 1))

    def _path(self, name, key):
        return RAW / name / f"{key}.jsonl.gz"

    def _read(self, name, key):
        with gzip.open(self._path(name, key), "rt", encoding="utf-8") as fh:
            return [json.loads(l)["record"] for l in fh]

    def _write(self, name, key, endpoint, params, data):
        records = data if isinstance(data, list) else [data]
        meta = {"_loaded_at_utc": datetime.now(timezone.utc).isoformat(), "_run_id": self.run_id,
                "_source_endpoint": endpoint, "_request_params": json.dumps(params or {}, sort_keys=True)}
        path = self._path(name, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps({**meta, "record": rec}) + "\n")
        tmp.rename(path)
        self._manifest(f"{name}/{key}", endpoint, params, len(records), 200, path.stat().st_size)
        log.info("%-48s rows=%-7d %.1f MB gz", f"{name}/{key}", len(records), path.stat().st_size / 1e6)

    def _manifest(self, unit, endpoint, params, rows, status, size=0):
        if status == 200:
            self.done.add(unit)
        with open(MANIFEST, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"unit": unit, "endpoint": endpoint, "params": params, "rows": rows,
                                 "status": status, "gz_bytes": size, "run_id": self.run_id,
                                 "at": datetime.now(timezone.utc).isoformat()}) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", nargs="+", type=int, default=[2026, 2027])   # season = the year it ends
    ap.add_argument("--sample", type=int, default=40, help="games and players sampled per season for the per-game and per-player endpoints")
    ap.add_argument("--run-id", default="pull-2026-2027-001")
    ap.add_argument("--plan", action="store_true")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    client, _ = make_client()
    p = Puller(client, args.run_id, args.plan)
    info = client.get("info", None, "backfill", args.run_id + "-info")        # consumes no calls
    log.info("API pool: used %s, remaining %s of %s", info["usedCalls"], info["remainingCalls"], info["monthlyLimit"])
    p.remaining = info["remainingCalls"]

    # static / reference data
    for name, ep in [("venues", "venues"), ("conferences", "conferences"), ("conferences_history", "conferences/history"),
                     ("lines_providers", "lines/providers"), ("plays_types", "plays/types"),
                     ("draft_teams", "draft/teams"), ("draft_positions", "draft/positions")]:
        p.unit(name, "all", ep)
    confs = p.unit("conferences", "all", "conferences", keep=True) or []
    conf_names = [c["name"] for c in confs]

    for season in args.seasons:
        s = {"season": season}
        tag = f"season{season}"
        teams = p.unit("teams", tag, "teams", s, keep=True) or []
        team_names = [t.get("school") or t.get("name") for t in teams]
        team_ids = [t["id"] for t in teams]
        p.unit("teams_directory", tag, "teams/directory", s)
        p.unit("teams_roster", tag, "teams/roster", s)
        for name, ep in [("stats_team_season", "stats/team/season"), ("stats_team_leaderboard", "stats/team/leaderboard"),
                         ("stats_player_season", "stats/player/season"), ("ratings_srs", "ratings/srs"),
                         ("ratings_adjusted", "ratings/adjusted"), ("ratings_elo", "ratings/elo"),
                         ("rankings", "rankings")]:
            p.unit(name, tag, ep, s)
        for name, ep in [("recruiting_players", "recruiting/players"), ("recruiting_teams", "recruiting/teams"),
                         ("recruiting_portal", "recruiting/portal"), ("draft_picks", "draft/picks")]:
            p.unit(name, tag, ep, {"year": season})
        for name, ep in [("stats_team_shooting", "stats/team/shooting/season"), ("stats_player_shooting", "stats/player/shooting/season")]:
            for conf in conf_names:
                p.unit(name, f"{tag}_{conf.replace(' ', '_').replace('/', '-')}", ep, {**s, "conference": conf})

        # capped, date-windowed endpoints: games first (also gives the dates for plays)
        games = []
        for name, ep, cap, idf in CAPPED:
            size = 16 if name == "games_players" else 30      # initial window in days; splits further if capped
            cur, end = datetime(season - 1, 10, 1, tzinfo=timezone.utc), datetime(season, 7, 1, tzinfo=timezone.utc)
            while cur < end:
                nxt = min(cur + timedelta(days=size), end)
                rows = p.capped(name, ep, cap, idf, season, tag, iso(cur), iso(nxt))
                if name == "games":
                    games += rows
                cur = nxt

        # plays: one call per UTC date (the endpoint takes a UTC date). A game that starts late in the UTC day can
        # run past midnight UTC, so the next date is pulled as well.
        dates = set()
        for g in games:
            when = datetime.fromisoformat(g["startDate"].replace("Z", "+00:00")).astimezone(timezone.utc)
            dates.add(when.date())
            if when.hour >= 21:
                dates.add(when.date() + timedelta(days=1))
        for d in sorted(dates):
            p.unit("plays_date", d.isoformat(), "plays/date", {"date": d.isoformat()})

        # plays per team and per tournament (complete; both repeat plays/date but are filtered differently)
        for tname in team_names:
            p.unit("plays_team", f"{tag}_{tname.replace(' ', '_').replace('/', '-')}", "plays/team", {**s, "team": tname})
        for tour in sorted({g["tournament"] for g in games if g.get("tournament")}):
            p.unit("plays_tournament", f"{tag}_{tour.replace(' ', '_').replace('/', '-')}", "plays/tournament", {**s, "tournament": tour})

        # per-game and per-player endpoints cost one call each (about 5,700 games and 10,000 players a season), so
        # take an evenly spaced sample of finished games and of players: enough to read their shape and to
        # compare them with plays/date, lineups/team and substitutions/team.
        final = sorted((g for g in games if str(g.get("status")).lower() == "final"), key=lambda g: g["id"])
        for g in final[:: max(1, len(final) // max(1, args.sample))][: args.sample]:
            for name, ep in [("plays_game", "plays/game"), ("substitutions_game", "substitutions/game"), ("lineups_game", "lineups/game")]:
                p.unit(name, f"{tag}_{g['id']}", f"{ep}/{g['id']}")
        pstats = sorted(p.unit("stats_player_season", tag, "stats/player/season", s, keep=True) or [], key=lambda r: r["athleteId"])
        for r in pstats[:: max(1, len(pstats) // max(1, args.sample))][: args.sample]:
            for name, ep in [("plays_player", "plays/player"), ("substitutions_player", "substitutions/player")]:
                p.unit(name, f"{tag}_{r['athleteId']}", f"{ep}/{r['athleteId']}", s)

        # per-team views that have no season-wide form
        for tid, tname in zip(team_ids, team_names):
            p.unit("lineups_team", f"{tag}_{tid}", "lineups/team", {**s, "team": tname})
            p.unit("substitutions_team", f"{tag}_{tid}", "substitutions/team", {**s, "team": tname})
            p.unit("ratings_history", f"{tag}_{tid}", "ratings/history", {**s, "team": tname})
            p.unit("team_season_overview", f"{tag}_{tid}", f"teams/{tid}/season/{season}/overview")

    p.unit("scoreboard", "snapshot-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S"), "scoreboard")
    if p.split_units:
        print(f"{len(p.split_units)} windows hit an API cap and were split")
    print(f"{'PLAN' if args.plan else 'DONE'}: {p.planned} calls {'to make' if args.plan else 'made'}; "
          f"{len(p.done)} units already in the manifest")


main()
