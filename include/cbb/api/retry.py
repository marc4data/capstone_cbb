"""Backoff with jitter and Retry-After handling (OP-04). Pure functions: no sleeping here."""
from __future__ import annotations

import random
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class RetryAfterTooLong(Exception):
    """The server asked us to wait longer than we are willing to."""


def parse_retry_after(value, now: datetime | None = None) -> float | None:
    """Retry-After is either seconds or an HTTP date. Return seconds to wait, or None."""
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - (now or datetime.now(timezone.utc))).total_seconds())


def next_delay(attempt: int, status: int | None, retry_after, cfg: dict, rng=random.random) -> float:
    """Seconds to sleep before attempt+1. `attempt` counts from 1.

    Exponential backoff with full jitter: uniform(0, min(max_delay, base * 2**(attempt-1))).
    On a 429 the server's Retry-After is honored as a floor.
    """
    ceiling = min(cfg["max_delay_s"], cfg["base_delay_s"] * 2 ** (attempt - 1))
    delay = rng() * ceiling
    if status == 429:
        wait = parse_retry_after(retry_after)
        if wait is not None:
            if wait > cfg["max_retry_after_s"]:
                raise RetryAfterTooLong(f"Retry-After {wait:.0f}s exceeds {cfg['max_retry_after_s']}s")
            delay = max(delay, wait)
    return delay
