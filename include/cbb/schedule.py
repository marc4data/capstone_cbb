"""When a daily cron (minute, hour, then * * *) next fires. All in UTC (OP-10); the app shows Pacific beside it."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


def next_daily_run(cron: str, now_utc: datetime) -> datetime:
    minute, hour, *rest = cron.split()
    if rest != ["*", "*", "*"] or not (minute.isdigit() and hour.isdigit()):
        raise ValueError(f"only a daily 'M H * * *' cron is understood, got {cron!r}")
    due = now_utc.astimezone(timezone.utc).replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
    return due if due > now_utc else due + timedelta(days=1)
