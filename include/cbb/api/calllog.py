"""The CBBD call log (OP-01): one row per HTTP attempt, in ops.api_call_log."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

CALLERS = ("backfill", "daily", "live", "adhoc")

# Params that must never reach the log (CLAUDE.md rule 2).
_SECRET_PARAMS = {"api_key", "apikey", "key", "token", "access_token", "authorization", "password"}


def scrub_params(params: dict | None) -> str:
    clean = {k: v for k, v in (params or {}).items() if k.lower() not in _SECRET_PARAMS}
    return json.dumps(clean, sort_keys=True, default=str)


def month_start_utc(now: datetime) -> datetime:
    now = now.astimezone(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


@dataclass(frozen=True)
class CallRecord:
    called_at_utc: datetime
    endpoint: str
    params: str          # JSON text, already scrubbed
    status: int | None   # None when no response arrived (network error)
    latency_ms: int
    run_id: str
    caller: str
    tag: str = ""     # compact JSON {dag, task, ds, run}: joins this row to QUERY_HISTORY and ops.pipeline_run_log (OP-26)

    def __post_init__(self):
        if self.caller not in CALLERS:
            raise ValueError(f"caller must be one of {CALLERS}, got {self.caller!r}")


class InMemoryCallLog:
    """For tests and dry runs. Same interface as SnowflakeCallLog."""

    def __init__(self):
        self.records: list[CallRecord] = []

    def record(self, rec: CallRecord) -> None:
        self.records.append(rec)

    def month_to_date(self, callers=None, now: datetime | None = None) -> int:
        start = month_start_utc(now or datetime.now(timezone.utc))
        return sum(
            1 for r in self.records
            if r.called_at_utc >= start and (callers is None or r.caller in callers)
        )


class SnowflakeCallLog:
    """Writes to ops.api_call_log. `connect` returns a Snowflake connection (a context manager)."""

    INSERT = (
        "insert into ops.api_call_log "
        "(called_at_utc, endpoint, params, status, latency_ms, run_id, caller, tag) "
        "values (%s, %s, %s, %s, %s, %s, %s, %s)"
    )
    COUNT = "select count(*) from ops.api_call_log where called_at_utc >= %s"
    COUNT_CALLERS = COUNT + " and caller in ({marks})"

    def __init__(self, connect):
        self._connect = connect

    def record(self, rec: CallRecord) -> None:
        with self._connect() as conn:
            conn.cursor().execute(self.INSERT, (
                rec.called_at_utc.replace(tzinfo=None), rec.endpoint, rec.params, rec.status,
                rec.latency_ms, rec.run_id, rec.caller, rec.tag,
            ))

    def month_to_date(self, callers=None, now: datetime | None = None) -> int:
        start = month_start_utc(now or datetime.now(timezone.utc)).replace(tzinfo=None)
        if callers is None:
            sql, args = self.COUNT, (start,)
        else:
            callers = tuple(callers)
            sql = self.COUNT_CALLERS.format(marks=", ".join(["%s"] * len(callers)))
            args = (start, *callers)
        with self._connect() as conn:
            return conn.cursor().execute(sql, args).fetchone()[0]


class FileCallLog:
    """JSON-lines call log for use before the Snowflake ops schema exists (and as a local fallback).

    One line per attempt, same fields as ops.api_call_log. The file is git-ignored.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, rec: CallRecord) -> None:
        row = asdict(rec)
        row["called_at_utc"] = rec.called_at_utc.astimezone(timezone.utc).isoformat()
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")

    def month_to_date(self, callers=None, now: datetime | None = None) -> int:
        if not self.path.exists():
            return 0
        start = month_start_utc(now or datetime.now(timezone.utc))
        count = 0
        with open(self.path, encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                when = datetime.fromisoformat(row["called_at_utc"])
                if when >= start and (callers is None or row["caller"] in callers):
                    count += 1
        return count
