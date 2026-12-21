"""R-054: the light-data snapshot behind the hourly Saturday post. One CBBD `games` call for the Pacific day, stored in
ops.saturday_games (no Iceberg, no dbt). Pure parts first, so they are testable without a network."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from cbb import queries
from cbb.daily.window import season_of
from cbb.rules import PACIFIC


def day_bounds(day: date) -> tuple[str, str]:
    """The Pacific calendar day as UTC instants (start inclusive, end exclusive), so late West Coast and Hawaii games are in it."""
    start = datetime(day.year, day.month, day.day, tzinfo=PACIFIC)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=PACIFIC)
    f = lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f(start), f(end)


def _naive_utc(text: str | None):
    return None if not text else datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)


def snapshot_rows(raw: list[dict], snapshot_at: datetime, run_id: str, day: date) -> list[tuple]:
    """CBBD games rows as ops.saturday_games rows. `periods` is how many periods have points: a live game's progress."""
    out = []
    for g in raw:
        periods = g.get("homePeriodPoints")
        out.append((snapshot_at, run_id, day.isoformat(), g["id"], g["status"], _naive_utc(g.get("startDate")), g.get("homeTeam"),
                    g.get("awayTeam"), g.get("homePoints"), g.get("awayPoints"), len(periods) if periods else None))
    return out


def take(client, conn, day: date, run_id: str, tag: str, database: str, ops: str, now: datetime | None = None) -> dict:
    """One call, one snapshot. A rerun of the same run replaces its own rows (idempotent)."""
    start, end = day_bounds(day)
    raw = client.get("games", {"season": season_of(day), "startDateRange": start, "endDateRange": end}, "live", run_id, tag)
    rows = snapshot_rows(raw, (now or datetime.now(timezone.utc)).replace(tzinfo=None), run_id, day)
    cur = conn.cursor()
    cur.execute(queries.delete_saturday_snapshot(database, ops), (run_id,))
    if rows:
        cur.executemany(queries.insert_saturday_game(database, ops), rows)
    counts: dict = {}
    for r in rows:
        counts[r[4]] = counts.get(r[4], 0) + 1
    return {"day": day.isoformat(), "games": len(rows), "by_status": counts, "calls": 1}
