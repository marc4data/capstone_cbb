"""Fetch a date range from an endpoint that silently truncates at a cap, splitting until nothing is cut off.

The CBBD docs say games, games/media, games/teams and lines return "up to 3,000 games" and games/players
"up to 1,000", but games/teams and games/players return two rows per game and were seen stopping at exactly
3,000 and 1,000 ROWS. A response that reaches the cap is therefore treated as possibly incomplete.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

_FMT = "%Y-%m-%dT%H:%M:%SZ"


class CapNotResolved(Exception):
    """A window as small as `min_span` still returned the cap: rows may be missing."""


def fetch_capped(fetch, start: str, end: str, cap: int, min_span=timedelta(hours=1), stats=None):
    """Return all rows in [start, end). `fetch(start, end)` returns a list. `stats` collects counts."""
    stats = stats if stats is not None else {"calls": 0, "splits": 0}
    rows = fetch(start, end)
    stats["calls"] += 1
    if len(rows) < cap:
        return rows
    lo, hi = (datetime.strptime(x, _FMT).replace(tzinfo=timezone.utc) for x in (start, end))
    if hi - lo <= min_span:
        raise CapNotResolved(f"{start}..{end} still returned {len(rows)} rows (cap {cap})")
    mid = (lo + (hi - lo) / 2).replace(minute=0, second=0, microsecond=0).strftime(_FMT)
    stats["splits"] += 1
    return fetch_capped(fetch, start, mid, cap, min_span, stats) + fetch_capped(fetch, mid, end, cap, min_span, stats)
