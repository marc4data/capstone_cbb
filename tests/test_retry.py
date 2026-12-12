"""OP-04: exponential backoff with jitter, Retry-After honored, capped attempts."""
from datetime import datetime, timezone

import pytest

from cbb.api.retry import RetryAfterTooLong, next_delay, parse_retry_after


def test_parse_seconds_and_missing():
    assert parse_retry_after("7") == 7.0
    assert parse_retry_after(None) is None
    assert parse_retry_after("soon") is None


def test_parse_http_date():
    now = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    assert parse_retry_after("Fri, 11 Dec 2026 12:00:30 GMT", now=now) == 30.0


def test_backoff_doubles_then_caps(cfg):
    r = cfg["api"]["retries"]
    top = lambda: 1.0                      # rng at its maximum: the delay equals the ceiling
    assert [next_delay(a, 503, None, r, rng=top) for a in (1, 2, 3)] == [1.0, 2.0, 4.0]
    assert next_delay(10, 503, None, r, rng=top) == r["max_delay_s"]


def test_backoff_is_jittered(cfg):
    r = cfg["api"]["retries"]
    assert next_delay(3, 503, None, r, rng=lambda: 0.0) == 0.0
    assert next_delay(3, 503, None, r, rng=lambda: 0.5) == 2.0


def test_429_honors_retry_after_as_a_floor(cfg):
    r = cfg["api"]["retries"]
    assert next_delay(1, 429, "12", r, rng=lambda: 0.0) == 12.0


def test_retry_after_ignored_on_other_statuses(cfg):
    r = cfg["api"]["retries"]
    assert next_delay(1, 503, "12", r, rng=lambda: 0.0) == 0.0


def test_retry_after_too_long_raises(cfg):
    r = cfg["api"]["retries"]
    with pytest.raises(RetryAfterTooLong):
        next_delay(1, 429, str(r["max_retry_after_s"] + 1), r)
