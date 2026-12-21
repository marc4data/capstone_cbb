"""R-052: when each post series is due. Pure functions, no Airflow and no network, so the rules can be tested and read in one place.

A scheduled cbb_daily run's `ds` is the run day, and it runs at 12:00 UTC (4 or 5 AM Pacific), so `ds` is also the Pacific date.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def weekday(ds: str) -> str:
    return DAYS[date.fromisoformat(ds).weekday()]


def week_complete(ds: str, cfg: dict) -> bool:
    """True only for the cbb_daily run whose load holds every Saturday final (default: the Sunday 12:00 UTC run)."""
    return weekday(ds) == cfg["agent"]["week_complete_run_day"]


def series_due(series: str, ds: str, cfg: dict) -> bool:
    """A series with a `day` runs only on that Pacific weekday; one without a `day` runs on every start of its trigger."""
    day = cfg["agent"]["series"][series].get("day")
    return day is None or weekday(ds) == day


def series_for(trigger: str, cfg: dict) -> list[str]:
    return [s for s, c in cfg["agent"]["series"].items() if c["trigger"] == trigger]


def pacific(when_utc: datetime) -> datetime:
    when = when_utc if when_utc.tzinfo else when_utc.replace(tzinfo=timezone.utc)
    return when.astimezone(PACIFIC)


def last_weekday_on_or_before(d: date, weekday_index: int) -> date:
    return d - timedelta(days=(d.weekday() - weekday_index) % 7)


def period_key(series: str, cfg: dict, when_utc: datetime, rows: list[dict] | None = None, override: str = "") -> str:
    """The period a post covers, so a series has one post per period and not one per ISO week of the posting time.

    game_week: the Saturday the game week ends with (the latest Saturday on or before the Pacific posting date).
    friday: the Friday the slate starts on. date: the Pacific date covered (yesterday, unless `override`). poll_week: the Monday of
    the latest poll's week, from the mart rows. hour: the Pacific date and hour of the post. `override` replaces the period
    (a post made by hand for an earlier game week or day); it is an ISO date for every kind but `hour`, where it is `date-HH`.
    """
    kind = cfg["agent"]["series"][series]["period"]
    local = pacific(when_utc)
    if override:
        if kind == "hour":
            return f"hour:{override}"
        d = date.fromisoformat(override)
        return {"game_week": f"game_week:{d.isoformat()}", "friday": f"friday:{d.isoformat()}", "date": f"date:{d.isoformat()}",
                "poll_week": f"poll_week:{(d - timedelta(days=d.weekday())).isoformat()}"}[kind]
    today = local.date()
    if kind == "game_week":
        return f"game_week:{last_weekday_on_or_before(today, 5).isoformat()}"
    if kind == "friday":
        return f"friday:{last_weekday_on_or_before(today, 4).isoformat()}"
    if kind == "date":
        return f"date:{(today - timedelta(days=1)).isoformat()}"
    if kind == "poll_week":
        polls = [r["poll_date"] for r in (rows or []) if r.get("poll_date")]
        if not polls:
            raise ValueError("a movers post needs the poll date from the mart rows")
        latest = date.fromisoformat(max(polls)[:10])
        return f"poll_week:{(latest - timedelta(days=latest.weekday())).isoformat()}"
    return f"hour:{local.strftime('%Y-%m-%d-%H')}"
