"""Daily extraction steps. Each returns a small JSON summary (OP-21): counts and ids, never rows."""
from __future__ import annotations

from datetime import date

from cbb.api.windows import fetch_capped
from cbb.daily.window import bounds, season_of




def extract_windowed(item: dict, dates: list[date], *, client, landing, ds, run_id, tag, forward: list[date] = ()) -> dict:
    """games, games/media, games/teams, games/players, lines for the whole date window, split if capped.

    Items marked `forward` also cover the upcoming `forward` dates (R-028); box scores never do."""
    if item.get("forward") and forward:
        dates = list(dates) + list(forward)
    start, end = bounds(dates)
    season = season_of(dates[-1])
    seasons = {season_of(d) for d in dates}
    stats = {"calls": 0, "splits": 0}
    rows = []
    for s in sorted(seasons):                       # a window never spans seasons in practice; handle it anyway
        def fetch(a, b, s=s):
            return client.get(item["endpoint"], {"season": s, "startDateRange": a, "endDateRange": b}, "daily", run_id, tag)
        rows += fetch_capped(fetch, start, end, item["cap"], stats=stats)
    landing.write(item["dataset"], ds, "window", item["endpoint"], {"startDateRange": start, "endDateRange": end}, rows, run_id, tag)
    return {"dataset": item["dataset"], "rows": len(rows), "calls": stats["calls"], "splits": stats["splits"], "season": season}


def extract_per_date(item: dict, dates: list[date], *, client, landing, ds, run_id, tag) -> dict:
    """One call per UTC date (plays/date)."""
    total = 0
    for d in dates:
        params = {"date": d.isoformat()}
        rows = client.get(item["endpoint"], params, "daily", run_id, tag)
        landing.write(item["dataset"], ds, d.isoformat(), item["endpoint"], params, rows, run_id, tag)
        total += len(rows)
    return {"dataset": item["dataset"], "rows": total, "calls": len(dates), "dates": [d.isoformat() for d in dates]}


def extract_season_wide(item: dict, dates: list[date], *, client, landing, ds, run_id, tag) -> dict:
    season = season_of(dates[-1])
    params = {"season": season}
    rows = client.get(item["endpoint"], params, "daily", run_id, tag)
    landing.write(item["dataset"], ds, f"season{season}", item["endpoint"], params, rows, run_id, tag)
    return {"dataset": item["dataset"], "rows": len(rows), "calls": 1, "season": season}
