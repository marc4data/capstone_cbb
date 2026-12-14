"""Raw landing in Iceberg with write-audit-publish (FR-01, FR-02, FR-03, FR-06). Adapted from the class's stock_wap.py.

One raw table per dataset, created by SNOWFLAKE (scripts/setup_snowflake.py; tables PyIceberg creates never show up in the
linked database). PyIceberg only writes to them. Schemas and partitions come from `datasets`.

stage()   writes one scope (dates, a season or the whole table) to a private branch; main is not touched. Never creates a table.
audit()   reads the branch back and checks the data: row count, null keys, duplicate natural keys, empty game days.
publish() moves main to the audited snapshot only if main is still where staging started.
"""
from __future__ import annotations

import json
from datetime import date
from hashlib import sha256

from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.table.update import AssertRefSnapshotId, AssertTableUUID, RemoveSnapshotRefUpdate, SetSnapshotRefUpdate
from pyiceberg.table.update.snapshot import ManageSnapshots

from cbb.iceberg import datasets


class AuditFailed(Exception):
    """`checks` names every audit check that went red: row_count, null_key, duplicate_key, empty_game_day, null_record."""

    def __init__(self, message: str, checks: list[str] | None = None):
        super().__init__(message)
        self.checks = checks or []


class TableMissing(Exception):
    pass


def table_name(namespace: str, prefix: str, dataset: str) -> str:
    return f"{namespace}.{prefix}{dataset}"


def _head(table, branch="main"):
    ref = table.refs().get(branch)
    return ref.snapshot_id if ref else None


def branch_name(run_id: str, dataset: str) -> str:
    return "audit_" + sha256(f"{run_id}|{dataset}".encode()).hexdigest()[:32]


def load_table(catalog, target: str):
    try:
        return catalog.load_table(target)
    except NoSuchTableError:
        raise TableMissing(f"{target} does not exist in the catalog. Snowflake creates every raw table: "
                           "create it with scripts/setup_snowflake.py (PyIceberg never creates one).") from None


def _staged_summary(table, target, dataset, branch, snapshot_id, scope) -> dict:
    p = table.snapshot_by_id(snapshot_id).summary
    base = p.get("cbb-base")
    return {"target": target, "dataset": dataset, "branch": branch, "snapshot_id": snapshot_id, "scope": scope,
            "base_id": int(base) if base not in (None, "None", "") else None, "rows": int(p["cbb-rows"]),
            "collapsed": int(p.get("cbb-collapsed", 0)), "outside_scope": int(p.get("cbb-outside", 0))}


def stage(catalog, target: str, dataset: str, run_id: str, envelopes: list[dict], scope: dict) -> dict:
    """Replace `scope` of the table on a private branch with `envelopes` (landed rows). Returns only snapshot metadata.

    Rows outside the scope are dropped (and counted): plays/date returns a game with an unknown tip-off for two request
    dates, and the copy outside the window belongs to the neighbouring load. Repeated natural keys collapse to the latest.
    """
    datasets.check_scope(dataset, scope)
    table = load_table(catalog, target)
    branch = branch_name(run_id, dataset)
    if (staged := _head(table, branch)) is not None:                      # a retry of the same run
        return _staged_summary(table, target, dataset, branch, staged, scope)
    built = datasets.build_rows(dataset, envelopes)
    inside = [r for r in built if datasets.in_scope(dataset, r, scope)]
    rows, collapsed = datasets.collapse(dataset, inside)
    data = datasets.to_arrow(dataset, rows)
    base_id = _head(table)
    if base_id is None:
        table.append(data.slice(0, 0))        # Iceberg needs a main snapshot before the first branch write
        base_id = _head(table)
    props = {"cbb-base": str(base_id), "cbb-rows": str(len(rows)), "cbb-run": run_id, "cbb-scope": json.dumps(scope),
             "cbb-collapsed": str(collapsed), "cbb-outside": str(len(built) - len(inside))}
    with table.transaction() as txn:
        ManageSnapshots(txn).create_branch(base_id, branch).commit()
        txn.overwrite(data, overwrite_filter=datasets.scope_expr(dataset, scope), branch=branch, snapshot_properties=props)
    return {"target": target, "dataset": dataset, "branch": branch, "snapshot_id": _head(table, branch), "base_id": base_id,
            "scope": scope, "rows": len(rows), "collapsed": collapsed, "outside_scope": len(built) - len(inside)}


def audit(catalog, staged: dict, expected_rows: int | None = None, completed_dates: set[date] | None = None) -> dict:
    """Read the staged scope back from the branch and fail, naming each check, on:
    row_count (not the number staged), null_key, duplicate_key (natural key typed columns), null_record (record_json) and
    empty_game_day (plays and box scores have no rows on a date in scope that has completed games).
    Dates with no completed game (such as zero-row future dates) never fail."""
    dataset = staged["dataset"]
    table = load_table(catalog, staged["target"])
    arrow = read_with_retry(table.scan(row_filter=datasets.scope_expr(dataset, staged["scope"]), snapshot_id=staged["snapshot_id"]))
    want = staged["rows"] if expected_rows is None else expected_rows
    problems, checks = [], []

    def red(check, message):
        checks.append(check)
        problems.append(f"{check}: {message}")
    if arrow.num_rows != want:
        red("row_count", f"{arrow.num_rows} rows in the staged scope, expected {want}")
    if (n := datasets.null_keys(dataset, arrow)):
        red("null_key", f"{n} rows with a null in the natural key {list(datasets.spec(dataset).key)}")
    if (n := datasets.duplicate_keys(dataset, arrow)):
        red("duplicate_key", f"{n} natural keys {list(datasets.spec(dataset).key)} appear more than once")
    if arrow.num_rows and arrow.column("record_json").null_count:
        red("null_record", "rows with a null record_json")
    if completed_dates is not None and datasets.spec(dataset).coverage:
        lo, hi = (date.fromisoformat(d) for d in staged["scope"]["dates"])
        have = {d for d in arrow.column("game_date").to_pylist() if d is not None}
        missing = sorted(d for d in completed_dates if lo <= d < hi and d not in have)
        if missing:
            red("empty_game_day", f"no rows on {len(missing)} date(s) with completed games: {[d.isoformat() for d in missing[:5]]}")
    if problems:
        raise AuditFailed(f"{staged['target']}: " + "; ".join(problems), checks)
    return {"target": staged["target"], "rows": arrow.num_rows, "snapshot_id": staged["snapshot_id"]}


def publish(catalog, staged: dict) -> dict:
    """Promote only the audited snapshot, and only if main has not moved since staging."""
    table = catalog.load_table(staged["target"])
    branch, snapshot_id, base_id = staged["branch"], staged["snapshot_id"], staged["base_id"]
    main_id, branch_id = _head(table), _head(table, branch)
    if main_id == snapshot_id and branch_id is None:
        return {**staged, "published": True, "already": True}
    if main_id != base_id or branch_id != snapshot_id:
        raise RuntimeError("main or the audit branch changed since staging; restage and audit before publishing")
    table.catalog.commit_table(
        table,
        requirements=(AssertTableUUID(uuid=table.metadata.table_uuid),
                      AssertRefSnapshotId(ref="main", snapshot_id=base_id),
                      AssertRefSnapshotId(ref=branch, snapshot_id=snapshot_id)),
        updates=(SetSnapshotRefUpdate(ref_name="main", type="branch", snapshot_id=snapshot_id),
                 RemoveSnapshotRefUpdate(ref_name=branch)),
    )
    return {**staged, "published": True, "main_snapshot_id": snapshot_id}


def abandon(catalog, staged: dict) -> None:
    """Drop a staged branch after a failed audit. main was never touched."""
    table = catalog.load_table(staged["target"])
    if _head(table, staged["branch"]) is not None:
        with table.transaction() as txn:
            ManageSnapshots(txn).remove_branch(staged["branch"]).commit()


def read_with_retry(scan, tries: int = 4, sleep=None):
    """`scan.to_arrow()` with a short backoff: S3 now and then answers a GetObject with INTERNAL_FAILURE (seen in R-006).
    Only OSError (what pyarrow raises for it) is retried; anything else, and the last failure, propagate."""
    import time
    sleep = sleep or time.sleep
    for attempt in range(tries):
        try:
            return scan.to_arrow()
        except OSError:
            if attempt == tries - 1:
                raise
            sleep(2 ** attempt)


def completed_game_dates(catalog, games_target: str, snapshot_id: int | None = None) -> set[date]:
    """Dates with at least one completed (`final`) game, from the games table (a staged branch snapshot, or main)."""
    from pyiceberg.expressions import EqualTo
    try:
        table = catalog.load_table(games_target)
    except NoSuchTableError:
        return set()
    if snapshot_id is None and _head(table) is None:
        return set()
    arrow = read_with_retry(table.scan(row_filter=EqualTo("status", "final"), selected_fields=("game_date",), snapshot_id=snapshot_id))
    return {d for d in arrow.column("game_date").to_pylist() if d is not None}


def drop_stale_branches(catalog, target: str) -> list[str]:
    """Remove audit branches an interrupted run left behind. Safe: there is one writer per table, and a branch is never main."""
    table = load_table(catalog, target)
    stale = [name for name in table.refs() if name.startswith("audit_")]
    if stale:
        with table.transaction() as txn:
            for name in stale:
                ManageSnapshots(txn).remove_branch(name).commit()
    return stale
