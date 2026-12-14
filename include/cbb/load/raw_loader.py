"""Bulk load of the raw files already pulled (explore/raw) into the Iceberg raw tables (FR-04). No API calls.

Each unit goes through the same stage -> audit -> publish as the daily load, then the tables are refreshed in Snowflake.
A unit is one dataset and one season, or for plays/date one calendar month of game dates, or `all` for reference data. A
checkpoint row records each finished unit; a rerun skips finished units, and even a repeated unit replaces its own scope.
"""
from __future__ import annotations

import glob
import gzip
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

from cbb.iceberg import datasets, wap

ORDER = ["games", "games_media", "lines", "games_teams", "games_players", "plays_date", "rankings", "teams", "stats_player_season",
         "ratings_adjusted", "conferences", "conferences_history", "plays_types"]
WINDOWED = {"games", "games_media", "lines", "games_teams", "games_players"}
SEASON_FILES = {"rankings", "teams", "stats_player_season", "ratings_adjusted"}
REFERENCE = {"conferences", "conferences_history", "plays_types"}


class MemoryCheckpoint:
    def __init__(self):
        self.rows = {}

    def done(self) -> set[tuple[str, str]]:
        return set(self.rows)

    def record(self, dataset, unit, source_rows, loaded_rows, snapshot_id, run_id):
        self.rows[(dataset, unit)] = (source_rows, loaded_rows, str(snapshot_id), run_id)


class SnowflakeCheckpoint:
    def __init__(self, conn, database: str, ops: str):
        from cbb import queries
        self.conn, self.q = conn, (queries.checkpoint_units(database, ops), queries.delete_checkpoint(database, ops), queries.insert_checkpoint(database, ops))

    def done(self) -> set[tuple[str, str]]:
        cur = self.conn.cursor()
        cur.execute(self.q[0])
        return {(a, b) for a, b in cur.fetchall()}

    def record(self, dataset, unit, source_rows, loaded_rows, snapshot_id, run_id):
        cur = self.conn.cursor()
        cur.execute("begin")
        try:
            cur.execute(self.q[1], (dataset, unit))
            cur.execute(self.q[2], (dataset, unit, source_rows, loaded_rows, str(snapshot_id), run_id, datetime.now(timezone.utc).replace(tzinfo=None)))
            cur.execute("commit")
        except Exception:
            cur.execute("rollback")
            raise


def read_file(path) -> list[dict]:
    """Envelopes of one pulled file; `_unit` is the file name without extension."""
    unit = Path(path).name.removesuffix(".jsonl.gz")
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return [{**json.loads(line), "_unit": unit} for line in fh]


def count_rows(path) -> int:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return sum(1 for _ in fh)


def plan_units(root, dataset: str, seasons: list[int]) -> tuple[list[dict], dict]:
    """[{dataset, unit, scope, files}] for one dataset, plus {'zero_row_files': n} for files skipped as empty."""
    root, units, skipped = Path(root), [], 0
    base = root / dataset
    if dataset in WINDOWED:
        for s in seasons:
            files = sorted(glob.glob(str(base / f"season{s}_*.jsonl.gz")))
            if files:
                units.append({"dataset": dataset, "unit": f"season{s}", "files": files,
                              "scope": datasets.dates_scope(date(s - 1, 7, 1), date(s, 7, 1))})
    elif dataset == "plays_date":
        by_month = {}
        for f in sorted(glob.glob(str(base / "*.jsonl.gz"))):
            d = date.fromisoformat(Path(f).name[:10])
            if not (date(min(seasons) - 1, 7, 1) <= d < date(max(seasons), 7, 1)):
                continue
            if count_rows(f) == 0:
                skipped += 1
                continue
            by_month.setdefault((d.year, d.month), []).append(f)
        units = [{"dataset": dataset, "unit": f"{y}-{m:02d}", "files": fs, "scope": datasets.month_scope(y, m)} for (y, m), fs in sorted(by_month.items())]
    elif dataset in SEASON_FILES:
        for s in seasons:
            f = base / f"season{s}.jsonl.gz"
            if f.exists():
                units.append({"dataset": dataset, "unit": f"season{s}", "files": [str(f)], "scope": {"season": s}})
    elif dataset in REFERENCE:
        f = base / "all.jsonl.gz"
        if f.exists():
            units.append({"dataset": dataset, "unit": "all", "files": [str(f)], "scope": {"all": True}})
    else:
        raise ValueError(f"No loader plan for dataset {dataset!r}")
    return units, {"zero_row_files": skipped}


def load_unit(catalog, target: str, unit: dict, run_id: str, games_target: str) -> dict:
    envelopes = [e for f in unit["files"] for e in read_file(f)]
    wap.drop_stale_branches(catalog, target)
    staged = wap.stage(catalog, target, unit["dataset"], run_id, envelopes, unit["scope"])
    completed = wap.completed_game_dates(catalog, games_target) if datasets.spec(unit["dataset"]).coverage else None
    try:
        wap.audit(catalog, staged, completed_dates=completed)
    except wap.AuditFailed:
        wap.abandon(catalog, staged)
        raise
    published = wap.publish(catalog, staged)
    return {"dataset": unit["dataset"], "unit": unit["unit"], "source_rows": len(envelopes), "loaded_rows": staged["rows"],
            "collapsed": staged["collapsed"], "outside_scope": staged["outside_scope"],
            "snapshot_id": published.get("main_snapshot_id", staged["snapshot_id"])}


def run(catalog, checkpoint, refresh, target_for, root, seasons: list[int], run_id: str, tag: dict, only: list[str] | None = None,
        log=print) -> dict:
    """Load every unit not yet in the checkpoint. Returns a small summary (OP-21); `tag` carries dag/task/ds/run (OP-26)."""
    done, summaries, skipped, units_total = checkpoint.done(), [], 0, 0
    games_target = target_for("games")
    for dataset in [d for d in ORDER if not only or d in only]:
        units, info = plan_units(root, dataset, seasons)
        skipped += info["zero_row_files"]
        units_total += len(units)
        for u in units:
            if (dataset, u["unit"]) in done:
                continue
            s = load_unit(catalog, target_for(dataset), u, run_id, games_target)
            checkpoint.record(dataset, u["unit"], s["source_rows"], s["loaded_rows"], s["snapshot_id"], run_id)
            summaries.append(s)
            log(json.dumps({**tag, **s}))
        if any(s["dataset"] == dataset for s in summaries):
            refresh(target_for(dataset))
    return {**tag, "units_total": units_total, "units_loaded": len(summaries), "zero_row_files_skipped": skipped,
            "rows_loaded": sum(s["loaded_rows"] for s in summaries), "collapsed": sum(s["collapsed"] for s in summaries),
            "outside_scope": sum(s["outside_scope"] for s in summaries)}
