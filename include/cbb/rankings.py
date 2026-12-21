"""R-055: has a new poll arrived? Pure comparisons, plus the one query that reads what the warehouse already knows."""
from __future__ import annotations

from datetime import date


def latest_poll_dates(rows: list[dict]) -> dict[str, str]:
    """The newest poll date per provider in a CBBD rankings response (rows with a rank only: an unranked team is not a poll)."""
    latest: dict[str, str] = {}
    for r in rows:
        if r.get("ranking") is None:
            continue
        day = str(r["pollDate"])[:10]
        if day > latest.get(r["pollType"], ""):
            latest[r["pollType"]] = day
    return latest


def new_polls(api_latest: dict[str, str], known: dict[str, str]) -> dict[str, str]:
    """The providers whose newest poll in the API is newer than the one the warehouse has: {provider: poll date}."""
    return {p: d for p, d in api_latest.items() if d > known.get(p, "")}


def known_polls(execute, database: str, marts: str, season: int) -> dict[str, str]:
    """The newest poll date per provider in dim_ranking_calendar. `execute(sql)` returns rows; identifiers come from .env."""
    for ident in (database, marts):
        if not ident.replace("_", "").isalnum():
            raise ValueError(f"unsafe identifier {ident!r}")
    rows = execute(f"select poll_type, max(poll_date) from {database}.{marts}.dim_ranking_calendar where season = {int(season)} group by 1")
    return {p: d.isoformat() if isinstance(d, date) else str(d) for p, d in rows}
