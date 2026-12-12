"""Audits on a landed daily batch (FR-06 audit rules): required keys present, no duplicate natural keys, and
consistency between datasets. Raises AuditFailed so the DAG stops before record_run."""
from __future__ import annotations


class AuditFailed(Exception):
    pass


def _keys(row, key):
    return tuple(row.get(k) for k in ([key] if isinstance(key, str) else key))


def audit_dataset(rows: list[dict], key) -> dict:
    keys = [_keys(r, key) for r in rows]
    missing = sum(1 for k in keys if any(v is None for v in k))
    dupes = len(keys) - len(set(keys))
    return {"rows": len(rows), "null_keys": missing, "duplicate_keys": dupes}


def audit_units(units: dict[str, list[dict]], key) -> dict:
    """Audit a dataset landed as several files (one per date). Duplicates WITHIN a file are errors. The same key in
    two files is expected for plays/date (a game with an unknown start time comes back for its own date and the
    day before) and is reported, not failed; staging keeps the latest copy per key (FR-30)."""
    per_file = [audit_dataset(rows, key) for rows in units.values()]
    everything = [r for rows in units.values() for r in rows]
    overall = audit_dataset(everything, key)
    within = sum(a["duplicate_keys"] for a in per_file)
    return {"rows": overall["rows"], "null_keys": overall["null_keys"], "duplicate_keys": within,
            "cross_file_duplicates": overall["duplicate_keys"] - within}


def verify_batch(landing, ds: str, cfg_daily: dict) -> dict:
    """Audit every dataset the daily run landed; fail on null or duplicate keys, or on box scores with no games."""
    items = cfg_daily["windowed"] + cfg_daily["per_date"] + cfg_daily["season_wide"]
    report, problems = {}, []
    for item in items:
        if item in cfg_daily["per_date"]:
            a = audit_units(landing.read_units(item["dataset"], ds), item["key"])
        else:
            a = audit_dataset(landing.read(item["dataset"], ds), item["key"])
        report[item["dataset"]] = a
        if a["null_keys"]:
            problems.append(f"{item['dataset']}: {a['null_keys']} rows with a null key")
        if a["duplicate_keys"]:
            problems.append(f"{item['dataset']}: {a['duplicate_keys']} duplicate keys")
    if report["games"]["rows"] == 0 and (report["games_teams"]["rows"] or report["plays_date"]["rows"]):
        problems.append("games is empty but box scores or plays have rows")
    if report["games"]["rows"] and not report["games_teams"]["rows"]:
        problems.append("games has rows but games_teams is empty")
    if problems:
        raise AuditFailed("; ".join(problems))
    return {"datasets": report, "failed": 0}
