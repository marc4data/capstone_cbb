from datetime import datetime, timezone

import pytest

from cbb.api import CallRecord, InMemoryCallLog, SnowflakeCallLog


def rec(when, caller="daily"):
    return CallRecord(when, "games", "{}", 200, 5, "run-1", caller)


def test_unknown_caller_is_rejected():
    with pytest.raises(ValueError):
        rec(datetime(2026, 12, 1, tzinfo=timezone.utc), caller="football")


def test_month_to_date_resets_on_the_first_utc():
    log = InMemoryCallLog()
    log.record(rec(datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc)))
    log.record(rec(datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)))
    log.record(rec(datetime(2026, 12, 5, tzinfo=timezone.utc), caller="live"))
    now = datetime(2026, 12, 11, tzinfo=timezone.utc)
    assert log.month_to_date(None, now) == 2
    assert log.month_to_date(("live",), now) == 1


class FakeCursor:
    def __init__(self, sink):
        self.sink = sink

    def execute(self, sql, args=()):
        self.sink.append((sql, args))
        return self

    def fetchone(self):
        return (42,)


class FakeConn:
    def __init__(self, sink):
        self.sink = sink

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return FakeCursor(self.sink)


def test_snowflake_log_uses_bound_parameters():
    sink = []
    log = SnowflakeCallLog(FakeConn(sink), "DB", "OPS_SCHEMA")
    log.record(rec(datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)))
    sql, args = sink[0]
    assert sql.startswith("insert into DB.OPS_SCHEMA.api_call_log") and "%s" in sql and "games" not in sql
    assert log.month_to_date(("live", "daily"), datetime(2026, 12, 11, tzinfo=timezone.utc)) == 42
    assert "caller in (%s, %s)" in sink[1][0]


def test_file_log_round_trips_and_counts_month_to_date(tmp_path):
    from cbb.api import FileCallLog
    log = FileCallLog(tmp_path / "calls.jsonl")
    assert log.month_to_date() == 0
    log.record(rec(datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc)))
    log.record(rec(datetime(2026, 12, 2, tzinfo=timezone.utc), caller="live"))
    log.record(rec(datetime(2026, 12, 3, tzinfo=timezone.utc)))
    now = datetime(2026, 12, 11, tzinfo=timezone.utc)
    assert log.month_to_date(None, now) == 2
    assert log.month_to_date(("live",), now) == 1
