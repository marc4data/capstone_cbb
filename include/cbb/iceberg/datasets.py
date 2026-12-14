"""One schema and partition spec per raw dataset (FR-02, FR-03). The single source for PyIceberg and for Snowflake DDL.

Every table has: typed columns pulled from the record at landing (season, game_date or week, the natural key), the FR-02
envelope (`_loaded_at_utc`, `_run_id`, `_tag`, `_source_endpoint`, `_request_params`, `_unit`) and `record_json`, the record
exactly as returned. Typed columns are nullable on purpose: a null key must reach the branch audit and fail there with a
name, not fail as a write error.

`game_date` is the UTC calendar date of the game's start timestamp (`startDate` / `gameStartDate`, which CBBD returns in
UTC). Times stay in UTC (FR-32); US/Eastern "game-local" dates are derived in dbt. A play that plays/date returns for two
request dates (a game with an unknown tip-off) therefore has one game_date, and the copies collapse by play id.

A `scope` says which rows a load replaces, so a rerun replaces and never appends (FR-04):
    {"dates": [lo, hi]}   game_date >= lo and < hi   (partitioned by season + game_date)
    {"season": 2026}      season == 2026             (rankings, season-level datasets)
    {"all": True}         the whole table            (reference datasets)
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import pyarrow as pa
from pyiceberg.expressions import AlwaysTrue, And, EqualTo, GreaterThanOrEqual, LessThan
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.transforms import IdentityTransform
from pyiceberg.types import DateType, IntegerType, LongType, NestedField, StringType, TimestampType


def _int(field):
    return lambda rec, env: int(rec[field]) if rec.get(field) is not None else None


def _str(field):
    return lambda rec, env: rec.get(field)


def _date(field):
    """UTC calendar date of an ISO timestamp such as 2026-12-10T19:00:00.000Z."""
    return lambda rec, env: date.fromisoformat(rec[field][:10]) if rec.get(field) else None


def _season(rec, env):
    """The record's season, or (teams, ratings) the season the file was requested for."""
    v = rec.get("season")
    if v is None:
        v = json.loads(env.get("_request_params") or "{}").get("season")
    return int(v) if v is not None else None


@dataclass(frozen=True)
class Col:
    name: str
    type: object
    fn: object


SEASON = Col("season", IntegerType(), _season)
WEEK = Col("week", IntegerType(), _int("week"))
POLL = Col("poll_type", StringType(), _str("pollType"))
TEAM = Col("team_id", LongType(), _int("teamId"))


@dataclass(frozen=True)
class Dataset:
    name: str
    typed: tuple
    partition: tuple          # column names, in order
    key: tuple                # natural key: column names (all typed)
    coverage: bool = False    # box scores and plays: a date with completed games must have rows (FR-06)

    @property
    def scope_kind(self) -> str:
        return "dates" if "game_date" in self.partition else ("season" if self.partition else "all")


SPECS = {d.name: d for d in (
    Dataset("games", (SEASON, Col("game_date", DateType(), _date("startDate")), Col("game_id", LongType(), _int("id")),
                      Col("status", StringType(), _str("status"))), ("season", "game_date"), ("game_id",)),
    Dataset("games_media", (SEASON, Col("game_date", DateType(), _date("startDate")), Col("game_id", LongType(), _int("gameId"))),
            ("season", "game_date"), ("game_id",)),
    Dataset("lines", (SEASON, Col("game_date", DateType(), _date("startDate")), Col("game_id", LongType(), _int("gameId"))),
            ("season", "game_date"), ("game_id",)),
    Dataset("games_teams", (SEASON, Col("game_date", DateType(), _date("startDate")), Col("game_id", LongType(), _int("gameId")), TEAM),
            ("season", "game_date"), ("game_id", "team_id"), coverage=True),
    Dataset("games_players", (SEASON, Col("game_date", DateType(), _date("startDate")), Col("game_id", LongType(), _int("gameId")), TEAM),
            ("season", "game_date"), ("game_id", "team_id"), coverage=True),
    Dataset("plays_date", (SEASON, Col("game_date", DateType(), _date("gameStartDate")), Col("game_id", LongType(), _int("gameId")),
                           Col("play_id", LongType(), _int("id"))), ("season", "game_date"), ("play_id",), coverage=True),
    Dataset("rankings", (SEASON, WEEK, POLL, TEAM), ("season", "week"), ("season", "week", "poll_type", "team_id")),
    Dataset("teams", (SEASON, Col("team_id", LongType(), _int("id"))), ("season",), ("season", "team_id")),
    Dataset("stats_player_season", (SEASON, TEAM, Col("athlete_id", LongType(), _int("athleteId"))), ("season",),
            ("season", "team_id", "athlete_id")),
    Dataset("ratings_adjusted", (SEASON, TEAM), ("season",), ("season", "team_id")),
    Dataset("conferences", (Col("conference_id", LongType(), _int("id")),), (), ("conference_id",)),
    Dataset("conferences_history", (Col("conference_id", LongType(), _int("id")),), (), ("conference_id",)),
    Dataset("plays_types", (Col("play_type_id", LongType(), _int("id")),), (), ("play_type_id",)),
)}

ENVELOPE = (("_loaded_at_utc", TimestampType(), True), ("_run_id", StringType(), True), ("_tag", StringType(), False),
            ("_source_endpoint", StringType(), True), ("_request_params", StringType(), False), ("_unit", StringType(), True),
            ("record_json", StringType(), True))


def spec(dataset: str) -> Dataset:
    try:
        return SPECS[dataset]
    except KeyError:
        raise KeyError(f"No raw table is defined for dataset {dataset!r}; known: {sorted(SPECS)}") from None


def fields(dataset: str) -> list[NestedField]:
    s = spec(dataset)
    cols = [(c.name, c.type, False) for c in s.typed] + list(ENVELOPE)
    return [NestedField(i, name, typ, required=req) for i, (name, typ, req) in enumerate(cols, start=1)]


def schema(dataset: str) -> Schema:
    return Schema(*fields(dataset))


def partition_spec(dataset: str) -> PartitionSpec:
    sch = schema(dataset)
    return PartitionSpec(*(PartitionField(source_id=sch.find_field(n).field_id, field_id=1000 + i, transform=IdentityTransform(), name=n)
                           for i, n in enumerate(spec(dataset).partition)))


def create_table(catalog, target: str, dataset: str):
    """Tests only. In production Snowflake creates every raw table (scripts/setup_snowflake.py); PyIceberg only writes."""
    return catalog.create_table(target, schema(dataset), partition_spec=partition_spec(dataset))


def build_rows(dataset: str, envelopes: list[dict]) -> list[dict]:
    """Landed envelopes -> one flat dict per row with the typed columns, the envelope columns and record_json."""
    s, out = spec(dataset), []
    for e in envelopes:
        rec = e["record"]
        row = {c.name: c.fn(rec, e) for c in s.typed}
        row["_loaded_at_utc"] = datetime.fromisoformat(e["_loaded_at_utc"]).astimezone(timezone.utc).replace(tzinfo=None)
        for k in ("_run_id", "_tag", "_source_endpoint", "_request_params", "_unit"):
            row[k] = e.get(k)
        row["record_json"] = json.dumps(rec, separators=(",", ":"))
        out.append(row)
    return out


def _key_of(s: Dataset, row: dict):
    k = tuple(row[n] for n in s.key)
    return None if any(v is None for v in k) else k


def collapse(dataset: str, rows: list[dict]) -> tuple[list[dict], int]:
    """One row per natural key, the latest `_loaded_at_utc` (the last one on a tie). Rows with a null key are kept so the
    audit can fail on them. Returns (rows, how many were collapsed away)."""
    s, best, keep = spec(dataset), {}, []
    for i, r in enumerate(rows):
        k = _key_of(s, r)
        if k is None:
            keep.append((i, r))
        elif k not in best or (r["_loaded_at_utc"], i) >= (best[k][1]["_loaded_at_utc"], best[k][0]):
            best[k] = (i, r)
    kept = sorted(keep + list(best.values()), key=lambda t: t[0])
    return [r for _, r in kept], len(rows) - len(kept)


def check_scope(dataset: str, scope: dict) -> dict:
    kind = spec(dataset).scope_kind
    if kind not in scope or len(scope) != 1:
        raise ValueError(f"{dataset} is replaced by {kind!r}; got scope {scope!r}")
    return scope


def dates_scope(lo: date, hi_exclusive: date) -> dict:
    return {"dates": [lo.isoformat(), hi_exclusive.isoformat()]}


def scope_expr(dataset: str, scope: dict):
    check_scope(dataset, scope)
    if "dates" in scope:
        lo, hi = (date.fromisoformat(d) for d in scope["dates"])
        return And(GreaterThanOrEqual("game_date", lo), LessThan("game_date", hi))
    if "season" in scope:
        return EqualTo("season", int(scope["season"]))
    return AlwaysTrue()


def in_scope(dataset: str, row: dict, scope: dict) -> bool:
    check_scope(dataset, scope)
    if "dates" in scope:
        lo, hi = (date.fromisoformat(d) for d in scope["dates"])
        return row["game_date"] is not None and lo <= row["game_date"] < hi
    if "season" in scope:
        return row["season"] == int(scope["season"])
    return True


def to_arrow(dataset: str, rows: list[dict]) -> pa.Table:
    sch = schema(dataset)
    return pa.Table.from_pydict({f.name: [r[f.name] for r in rows] for f in sch.fields}, schema=sch.as_arrow())


def duplicate_keys(dataset: str, arrow: pa.Table) -> int:
    """How many natural keys appear more than once in `arrow` (nulls are reported separately)."""
    s = spec(dataset)
    keys = [k for k in zip(*(arrow.column(n).to_pylist() for n in s.key)) if None not in k]
    return sum(1 for n in Counter(keys).values() if n > 1)


def null_keys(dataset: str, arrow: pa.Table) -> int:
    s = spec(dataset)
    return sum(1 for k in zip(*(arrow.column(n).to_pylist() for n in s.key)) if None in k)


def month_scope(year: int, month: int) -> dict:
    lo = date(year, month, 1)
    return dates_scope(lo, (lo + timedelta(days=32)).replace(day=1))
