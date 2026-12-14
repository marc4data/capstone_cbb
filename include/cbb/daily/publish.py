"""Stage, audit and publish a landed daily batch to Iceberg (FR-06). Each function returns small summaries (OP-21)."""
from __future__ import annotations

from cbb.iceberg import wap


def datasets(cfg_daily: dict) -> list[str]:
    return [i["dataset"] for k in ("windowed", "per_date", "season_wide") for i in cfg_daily[k]]


def stage_all(catalog, landing, target_for, ds: str, run_id: str, cfg_daily: dict) -> dict:
    """Stage every dataset's rows for `ds` on a private branch. An empty dataset is staged as an empty partition."""
    return {d: wap.stage(catalog, target_for(d), ds, run_id, landing.read_envelopes(d, ds)) for d in datasets(cfg_daily)}


def audit_all(catalog, staged: dict) -> dict:
    """Audit every staged branch. If any fails, drop all staged branches (main untouched) and raise."""
    results, failure = {}, None
    for d, s in staged.items():
        try:
            results[d] = wap.audit(catalog, s)
        except wap.AuditFailed as err:
            failure = failure or err
    if failure:
        for s in staged.values():
            wap.abandon(catalog, s)
        raise failure
    return results


def publish_all(catalog, staged: dict, refresh=None) -> dict:
    """Move `main` for every table, then (if given) `refresh(target)` each one so Snowflake reads the new snapshot.

    A failed refresh fails the task: `main` has moved but Snowflake would still show the old data. Rerunning is safe
    (a published table returns `already`, and refresh is idempotent).
    """
    published = {d: wap.publish(catalog, s) for d, s in staged.items()}
    if refresh:
        for d, r in published.items():
            try:
                refresh(r["target"])
            except Exception as err:
                raise RuntimeError(f"{r['target']}: published to main but the Snowflake refresh failed: {err}") from err
    return {d: {"snapshot_id": r.get("main_snapshot_id", r["snapshot_id"]), "rows": r["rows"], "target": r["target"]}
            for d, r in published.items()}
