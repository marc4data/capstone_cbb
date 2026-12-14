"""What the server may read and write. The allowlist below is the whole of it: no caller can name a table or send SQL."""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from cbb import queries
from cbb.config import load_config, require_env

SERIES = {"upcoming": "mart_upcoming_games", "slate": "mart_weekend_slate", "leaders": "mart_stat_leaders",
          "standouts": "mart_standout_games", "movers": "mart_ranking_movers"}
# R-044: the companion mart of a series: what its graphic needs beyond the candidates
EXTRA = {"movers": "mart_ranking_mover_results", "standouts": "mart_standout_game_logs"}
_RANKS = "home_ap_rank, away_ap_rank, home_coaches_rank, away_coaches_rank"
COLUMNS = {
    "mart_upcoming_games": f"game_id, game_date_local, tipoff_local, start_time_tbd, home_team, away_team, {_RANKS}, neutral_site, "
                           "consensus_spread, consensus_total, has_line, matchup_score, tv, streaming, home_net_rating, away_net_rating, score_rank",
    "mart_weekend_slate": f"slate_rank, day_rank, game_id, game_date_local, tipoff_local, start_time_tbd, home_team, away_team, {_RANKS}, "
                          "consensus_spread, consensus_total, has_line, neutral_site, matchup_score, tv, streaming, where_to_watch",
    "mart_stat_leaders": "category, leader_rank, athlete_id, player_name, team, games, team_games, value, as_of_game_date, "
                         "mpg, ppg, rpg, apg, threes_pg, fg_pct, ts_pct",
    "mart_standout_games": "candidate_id, candidate_type, game_id, athlete_id, game_date_local, player_name, team, opponent, points, "
                           "minutes, season_avg_before, prior_games, points_z, spread, team_score, opponent_score",
    "mart_ranking_movers": "season, poll_type, poll_date, team_id, team, rank, prev_rank, places_gained, move, days_since_prev_poll",
    "mart_ranking_mover_results": "poll_type, poll_date, team_id, team, game_id, game_date_local, opponent, opponent_rank, site, "
                                  "neutral_site, home_team, away_team, team_score, opponent_score, result",
    "mart_standout_game_logs": "candidate_id, athlete_id, player_name, team, game_id, game_date_local, opponent, points, minutes, "
                               "mean_before, sd_before, prior_games, is_standout",
}
RUN_LOG = "pipeline_run_log"


class TableNotAllowed(ValueError):
    pass


def mart_for(series: str) -> str:
    if series not in SERIES:
        raise TableNotAllowed(f"unknown series {series!r}: one of {sorted(SERIES)}")
    return SERIES[series]


def allowed_table(name: str) -> str:
    """The fully qualified name of a table the server may read. Anything else is refused."""
    if name in COLUMNS:
        return f'{queries.ident(require_env("SNOWFLAKE_DATABASE"))}.{queries.ident(require_env("DBT_SCHEMA_MARTS"))}.{name}'
    if name == RUN_LOG:
        return f'{queries.ident(require_env("SNOWFLAKE_DATABASE"))}.{queries.ident(require_env("SNOWFLAKE_SCHEMA_OPS"))}.{name}'
    raise TableNotAllowed(f"table {name!r} is not one the agent may read")


def _plain(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else round(float(v), 3)
    if isinstance(v, float):
        return round(v, 3)
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    return v


def shape(mart: str, row: dict) -> dict:
    """One mart row as the agent sees it: plain values, a stable id, and the spread spelled out."""
    r = {k: _plain(v) for k, v in row.items()}
    r["id"] = str({"mart_upcoming_games": lambda: r["game_id"], "mart_weekend_slate": lambda: r["game_id"],
                   "mart_stat_leaders": lambda: f"{r['category']}:{r['athlete_id']}",
                   "mart_standout_games": lambda: r["candidate_id"],
                   "mart_ranking_movers": lambda: f"{r['poll_type']}:{r['team_id']}",
                   "mart_ranking_mover_results": lambda: f"{r['poll_type']}:{r['team_id']}:{r['game_id']}",
                   "mart_standout_game_logs": lambda: f"{r['candidate_id']}:{r['game_id']}"}[mart]())
    if mart == "mart_ranking_mover_results":
        r["mover_id"] = f"{r['poll_type']}:{r['team_id']}"
    spread = r.get("consensus_spread")
    if spread is not None:                                              # negative = the home team is favoured
        r["favorite"] = r["home_team"] if spread < 0 else r["away_team"] if spread > 0 else "pick'em"
        r["spread_points"] = abs(spread)
    return r


def candidates(mart: str, rows: list[dict], limit: int, now_utc: datetime) -> list[dict]:
    """The finalists for one series (the pre-filters are already in the marts, AG-02)."""
    now = now_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(load_config()["time"]["game_tz"])).strftime("%Y-%m-%dT%H:%M:%S")
    if mart in ("mart_upcoming_games", "mart_weekend_slate"):
        ahead = [r for r in rows if (r.get("start_time_tbd") and r["game_date_local"] >= now[:10]) or (r.get("tipoff_local") or "") > now]
        return sorted(ahead, key=lambda r: (-r["matchup_score"], r["id"]))[:limit]
    if mart == "mart_stat_leaders":
        return sorted([r for r in rows if r["leader_rank"] <= 3], key=lambda r: (r["category"], r["leader_rank"], r["id"]))
    if mart == "mart_standout_games":
        players = sorted([r for r in rows if r["candidate_type"] == "player_game"], key=lambda r: -r["points_z"])
        upsets = sorted([r for r in rows if r["candidate_type"] == "team_upset"], key=lambda r: -r["spread"])
        return players[:limit] + upsets[:limit]
    moved = [r for r in rows if r["move"] != "unchanged"]
    return sorted(moved, key=lambda r: (-abs(r["places_gained"] or 0), r["rank"] or 99, r["id"]))[:limit * 2]


class SnowflakeStore:
    dry_run = False

    def __init__(self, tag: dict):
        self.tag, self._cm, self._conn = tag, None, None

    def _cursor(self):
        if self._conn is None:
            from cbb.airflow_common import tagged_connection
            from cbb.snowflake_conn import connect
            self._cm = tagged_connection(connect, **self.tag)
            self._conn = self._cm.__enter__()
        return self._conn.cursor()

    def _execute(self, sql: str, params=None):
        cur = self._cursor()
        cur.execute(sql, params)
        return cur

    def now(self) -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    def rows(self, mart: str) -> list[dict]:
        cur = self._execute(f"select {COLUMNS[mart]} from {allowed_table(mart)}")
        names = [c[0].lower() for c in cur.description]
        return [shape(mart, dict(zip(names, r))) for r in cur.fetchall()]

    def latest_run(self) -> dict | None:
        allowed_table(RUN_LOG)
        row = self._execute(queries.latest_daily_run(require_env("SNOWFLAKE_DATABASE"), require_env("SNOWFLAKE_SCHEMA_OPS"))).fetchone()
        return None if row is None else {"ds": row[0], "airflow_run_id": row[1], "recorded_at_utc": row[2], "quarantine_share_pct": row[3]}

    def mart_built_at(self, mart: str) -> datetime | None:
        allowed_table(mart)                                             # metadata of an allowed mart only
        row = self._execute(
            f"select convert_timezone('UTC', last_altered)::timestamp_ntz from {queries.ident(require_env('SNOWFLAKE_DATABASE'))}"
            ".information_schema.tables where table_schema = %s and table_name = %s",
            (queries.ident(require_env("DBT_SCHEMA_MARTS")), mart.upper())).fetchone()
        return row[0] if row else None

    def featured_game_ids(self, year: int, week: int) -> set:
        """Games already cited by a post of this ISO week that was not rejected, so another series can pick something else."""
        sql = queries.featured_game_ids(require_env("SNOWFLAKE_DATABASE"), require_env("SNOWFLAKE_SCHEMA_OPS"))
        return {int(r[0]) for r in self._execute(sql, (year, week)).fetchall()}

    def insert_post(self, p: dict) -> bool:
        sql = queries.insert_post(require_env("SNOWFLAKE_DATABASE"), require_env("SNOWFLAKE_SCHEMA_OPS"))
        cur = self._execute(sql, (p["post_id"], p["run_id"], p["series"], p["platform"], p["post_text"], p["post_len"],
                                  p["scheduled_for_utc"], p["embargo_until_utc"], p["review_status"], p["content_hash"],
                                  json.dumps(p["source_rows"]), json.dumps(p["images"]), p["content_hash"]))
        return cur.fetchone()[0] == 1

    def insert_action(self, a: dict) -> None:
        sql = queries.insert_action(require_env("SNOWFLAKE_DATABASE"), require_env("SNOWFLAKE_SCHEMA_OPS"))
        self._execute(sql, (a["run_id"], a["run_time_utc"], a["series"], json.dumps(a["evidence"]), json.dumps(a["decision"]),
                            a["action"], a["outcome"], a["model"], a["prompt_version"], a["tokens_in"], a["tokens_out"]))


class FixtureStore:
    """AG-07: the frozen real rows in agent/fixtures/. Nothing is written anywhere."""
    dry_run = True

    def __init__(self, folder: str | os.PathLike):
        self.folder = Path(folder)
        self.meta = json.loads((self.folder / "gate.json").read_text())

    def now(self) -> datetime:
        return datetime.fromisoformat(self.meta["frozen_at_utc"])

    def rows(self, mart: str) -> list[dict]:
        allowed = mart if mart in COLUMNS else allowed_table(mart)
        return json.loads((self.folder / f"{allowed}.json").read_text())["rows"]

    def latest_run(self) -> dict | None:
        run = self.meta["latest_run"]
        return run and {**run, "recorded_at_utc": datetime.fromisoformat(run["recorded_at_utc"])}

    def mart_built_at(self, mart: str) -> datetime | None:
        return datetime.fromisoformat(self.meta["mart_built_at_utc"][mart])

    def featured_game_ids(self, year: int, week: int) -> set:
        return set()

    def insert_post(self, p: dict) -> bool:
        return True

    def insert_action(self, a: dict) -> None:
        return None
