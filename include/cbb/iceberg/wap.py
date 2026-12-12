"""Raw landing in Iceberg with write-audit-publish (FR-01, FR-02, FR-06). Adapted from the class's stock_wap.py.

One raw table per dataset, in the Glue namespace. For now every table has the same envelope: the FR-02 columns plus
`record_json`, the record exactly as returned. Typed columns come with the data models, in dbt staging.
Partitioned by `ds`, the run date: a rerun of a date replaces that date's partition only.

stage()   writes this date to a private branch of the table; main is not touched.
audit()   checks the branch (row count, nulls, only this date's rows).
publish() moves main to the audited snapshot only if main is still where staging started.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from hashlib import sha256

import pyarrow as pa
from pyiceberg.expressions import EqualTo
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.table.update import AssertRefSnapshotId, AssertTableUUID, RemoveSnapshotRefUpdate, SetSnapshotRefUpdate
from pyiceberg.table.update.snapshot import ManageSnapshots
from pyiceberg.transforms import IdentityTransform
from pyiceberg.types import DateType, NestedField, StringType, TimestampType

SCHEMA = Schema(
    NestedField(1, "ds", DateType(), required=True),
    NestedField(2, "_loaded_at_utc", TimestampType(), required=True),
    NestedField(3, "_run_id", StringType(), required=True),
    NestedField(4, "_tag", StringType()),
    NestedField(5, "_source_endpoint", StringType(), required=True),
    NestedField(6, "_request_params", StringType()),
    NestedField(7, "_unit", StringType(), required=True),
    NestedField(8, "record_json", StringType(), required=True),
)
PARTITION = PartitionSpec(PartitionField(source_id=1, field_id=1000, transform=IdentityTransform(), name="ds"))


class AuditFailed(Exception):
    pass


def table_name(namespace: str, prefix: str, dataset: str) -> str:
    return f"{namespace}.{prefix}{dataset}"


def _head(table, branch="main"):
    ref = table.refs().get(branch)
    return ref.snapshot_id if ref else None


def branch_name(run_id: str, dataset: str) -> str:
    return "audit_" + sha256(f"{run_id}|{dataset}".encode()).hexdigest()[:32]


def to_arrow(rows: list[dict], ds: str, units: list[str] | None = None) -> pa.Table:
    """`rows` are landed envelopes: {"_loaded_at_utc", "_run_id", ..., "_unit", "record"}."""
    day = date.fromisoformat(ds)
    cols = {k: [] for k in ("ds", "_loaded_at_utc", "_run_id", "_tag", "_source_endpoint", "_request_params", "_unit", "record_json")}
    for r in rows:
        cols["ds"].append(day)
        cols["_loaded_at_utc"].append(datetime.fromisoformat(r["_loaded_at_utc"]).astimezone(timezone.utc).replace(tzinfo=None))
        for k in ("_run_id", "_tag", "_source_endpoint", "_request_params", "_unit"):
            cols[k].append(r.get(k))
        cols["record_json"].append(json.dumps(r["record"], separators=(",", ":")))
    return pa.Table.from_pydict(cols, schema=SCHEMA.as_arrow())


def stage(catalog, target: str, ds: str, run_id: str, rows: list[dict]) -> dict:
    """Replace date `ds` on a private branch. Returns only snapshot metadata."""
    dataset = target.split(".", 1)[1]
    table = catalog.create_table_if_not_exists(target, SCHEMA, partition_spec=PARTITION)
    branch = branch_name(run_id, dataset)
    if (staged := _head(table, branch)) is not None:                      # a retry of the same run
        summary = table.snapshot_by_id(staged).summary
        return {"target": target, "branch": branch, "snapshot_id": staged, "ds": ds,
                "base_id": int(summary["cbb-base"]) if summary.get("cbb-base") not in (None, "None", "") else None,
                "rows": int(summary["cbb-rows"])}
    base_id = _head(table)
    data = to_arrow(rows, ds)
    if base_id is None:
        table.append(data.slice(0, 0))        # Iceberg needs a main snapshot before the first branch write
        base_id = _head(table)
    props = {"cbb-ds": ds, "cbb-base": str(base_id), "cbb-rows": str(len(rows)), "cbb-run": run_id}
    with table.transaction() as txn:
        ManageSnapshots(txn).create_branch(base_id, branch).commit()
        txn.overwrite(data, overwrite_filter=EqualTo("ds", ds), branch=branch, snapshot_properties=props)
    return {"target": target, "branch": branch, "snapshot_id": _head(table, branch), "base_id": base_id, "ds": ds, "rows": len(rows)}


def audit(catalog, staged: dict, expected_rows: int | None = None) -> dict:
    """Read the branch back. Fails (and leaves main unchanged) on a wrong row count, nulls, or foreign dates."""
    table = catalog.load_table(staged["target"])
    arrow = table.scan(row_filter=EqualTo("ds", staged["ds"]), snapshot_id=staged["snapshot_id"]).to_arrow()
    want = staged["rows"] if expected_rows is None else expected_rows
    problems = []
    if arrow.num_rows != want:
        problems.append(f"{arrow.num_rows} rows in the staged partition, expected {want}")
    if arrow.num_rows and arrow.column("record_json").null_count:
        problems.append("rows with a null record_json")
    other = table.scan(row_filter=EqualTo("ds", staged["ds"]), snapshot_id=staged["snapshot_id"], selected_fields=("ds",)).to_arrow()
    if other.num_rows and {d.as_py() for d in other.column("ds")} != {date.fromisoformat(staged["ds"])}:
        problems.append("rows from another date in the partition")
    if problems:
        raise AuditFailed(f"{staged['target']}: " + "; ".join(problems))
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
