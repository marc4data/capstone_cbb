"""ops.pipeline_run_log (OP-22): one row per dag_id + interval start, replaced on every rerun."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class FileRunLog:
    """Local stand-in until Snowflake credentials are in place. Same replace-not-append behaviour."""

    def __init__(self, path):
        self.path = Path(path)

    def record(self, dag_id: str, ds: str, interval_start_utc: str, airflow_run_id: str, summary: dict,
               status: str = "success", failed_task: str | None = None, error: str | None = None) -> dict:
        rows = json.loads(self.path.read_text()) if self.path.exists() else []
        rows = [r for r in rows if not (r["dag_id"] == dag_id and r["interval_start_utc"] == interval_start_utc)]
        rows.append({"dag_id": dag_id, "ds": ds, "interval_start_utc": interval_start_utc, "airflow_run_id": airflow_run_id,
                     "summary": summary, "status": status, "failed_task": failed_task, "error": error, "recorded_at_utc": datetime.now(timezone.utc).isoformat()})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(rows, indent=1))
        return {"rows_for_interval": 1, "total_rows": len(rows)}


class SnowflakeRunLog:
    def __init__(self, conn, database: str, ops_schema: str):
        from cbb import queries
        self.conn = conn            # opened with airflow_common.tagged_connection (OP-20)
        self.delete, self.insert = queries.delete_run(database, ops_schema), queries.insert_run(database, ops_schema)

    def record(self, dag_id: str, ds: str, interval_start_utc: str, airflow_run_id: str, summary: dict,
               status: str = "success", failed_task: str | None = None, error: str | None = None) -> dict:
        cur = self.conn.cursor()
        cur.execute("begin")
        try:
            cur.execute(self.delete, (dag_id, interval_start_utc))
            cur.execute(self.insert, (dag_id, ds, interval_start_utc.replace("T", " ").rstrip("Z"), airflow_run_id,
                                      json.dumps(summary), datetime.now(timezone.utc).replace(tzinfo=None),
                                      status, failed_task, error))
            cur.execute("commit")
        except Exception:
            cur.execute("rollback")
            raise
        return {"rows_for_interval": 1}
