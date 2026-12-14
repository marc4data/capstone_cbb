"""Which dates a daily run loads (FR-05): the run date plus a look-back to catch stat corrections."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from cbb.airflow_common import parse_ds


def daily_dates(run_ds: str, lookback_days: int) -> list[date]:
    """`run_ds` (the day being loaded, UTC) and the `lookback_days` days before it, oldest first."""
    if lookback_days < 0:
        raise ValueError("lookback_days must be 0 or more")
    day = parse_ds(run_ds)
    return [day - timedelta(days=n) for n in range(lookback_days, -1, -1)]


def forward_dates(run_ds: str, forward_days: int) -> list[date]:
    """The `forward_days` days after `run_ds`, oldest first: upcoming games whose start time, TV and lines still move (R-028)."""
    if forward_days < 0:
        raise ValueError("forward_days must be 0 or more")
    day = parse_ds(run_ds)
    return [day + timedelta(days=n) for n in range(1, forward_days + 1)]


def season_of(day: date) -> int:
    """CBBD's `season` is the year the season ends: games from July on belong to the next year's season."""
    return day.year + 1 if day.month >= 7 else day.year


def bounds(dates: list[date]) -> tuple[str, str]:
    """ISO start (inclusive) and end (exclusive, the day after the last date) covering all `dates`."""
    start = datetime(dates[0].year, dates[0].month, dates[0].day, tzinfo=timezone.utc)
    end = datetime(dates[-1].year, dates[-1].month, dates[-1].day, tzinfo=timezone.utc) + timedelta(days=1)
    return start.strftime("%Y-%m-%dT%H:%M:%SZ"), end.strftime("%Y-%m-%dT%H:%M:%SZ")
