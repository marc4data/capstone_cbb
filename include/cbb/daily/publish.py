"""Stage, audit and publish a landed daily batch to Iceberg (FR-06). Each function returns small summaries (OP-21)."""
from __future__ import annotations

from datetime import date, timedelta

from cbb.iceberg import datasets, wap


def dataset_names(cfg_daily: dict) -> list[str]:
    return [i["dataset"] for k in ("windowed", "per_date", "season_wide") for i in cfg_daily[k]]


def dates_for(item: dict, dates: list[date], forward: list[date]) -> list[date]:
    return list(dates) + list(forward) if item.get("forward") else list(dates)


def scope_for(dataset: str, dates: list[date], season: int) -> dict:
    """What a daily run replaces: the date window, the season (rankings) or the whole table."""
    kind = datasets.spec(dataset).scope_kind
    if kind == "dates":
        return datasets.dates_scope(min(dates), max(dates) + timedelta(days=1))
    return {"season": season} if kind == "season" else {"all": True}


def stage_all(catalog, landing, target_for, ds: str, run_id: str, cfg_daily: dict, dates: list[date], season: int,
              forward: list[date] = ()) -> dict:
    """Stage every dataset's rows on a private branch. An empty dataset is staged as an empty scope.

    Datasets marked `forward` replace the past window plus the upcoming dates (R-028)."""
    items = {i["dataset"]: i for k in ("windowed", "per_date", "season_wide") for i in cfg_daily[k]}
    return {d: wap.stage(catalog, target_for(d), d, run_id, landing.read_envelopes(d, ds),
                         scope_for(d, dates_for(items[d], dates, list(forward)), season))
            for d in dataset_names(cfg_daily)}


def audit_all(catalog, staged: dict, games_target: str | None = None) -> dict:
    """Audit every staged branch. If any fails, drop all staged branches (main untouched) and raise.

    Plays and box scores must have rows on every date with completed games. Those dates come from the games branch
    staged in the same run, or (if games is not part of this batch) from games on main."""
    if "games" in staged:
        completed = wap.completed_game_dates(catalog, staged["games"]["target"], staged["games"]["snapshot_id"])
    elif games_target:
        completed = wap.completed_game_dates(catalog, games_target)
    else:
        completed = None
    results, failure = {}, None
    for d, s in staged.items():
        try:
            results[d] = wap.audit(catalog, s, completed_dates=completed)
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
