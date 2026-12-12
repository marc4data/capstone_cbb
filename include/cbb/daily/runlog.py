"""ops.pipeline_run_log (OP-22): one row per dag_id + interval start, replaced on every rerun."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class FileRunLog:
    """Local stand-in until Snowflake credentials are in place. Same replace-not-append behaviour."""

    def __init__(self, path):
        self.path = Path(path)

    def record(self, dag_id: str, ds: str, interval_start_utc: str, airflow_run_id: str, summary: dict) -> dict:
        rows = json.loads(self.path.read_text()) if self.path.exists() else []
        rows = [r for r in rows if not (r["dag_id"] == dag_id and r["interval_start_utc"] == interval_start_utc)]
        rows.append({"dag_id": dag_id, "ds": ds, "interval_start_utc": interval_start_utc, "airflow_run_id": airflow_run_id,
                     "summary": summary, "recorded_at_utc": datetime.now(timezone.utc).isoformat()})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(rows, indent=1))
        return {"rows_for_interval": 1, "total_rows": len(rows)}


class SnowflakeRunLog:
    DELETE = "delete from ops.pipeline_run_log_v2 where dag_id = %s and interval_start_utc = %s"
    INSERT = ("insert into ops.pipeline_run_log_v2 "
              "(dag_id, ds, interval_start_utc, airflow_run_id, summary, recorded_at_utc) "
              "select %s, %s, %s, %s, parse_json(%s), %s")

    def __init__(self, conn):
        self.conn = conn            # opened with airflow_common.tagged_connection (OP-20)

    def record(self, dag_id: str, ds: str, interval_start_utc: str, airflow_run_id: str, summary: dict) -> dict:
        cur = self.conn.cursor()
        cur.execute("begin")
        try:
            cur.execute(self.DELETE, (dag_id, interval_start_utc))
            cur.execute(self.INSERT, (dag_id, ds, interval_start_utc, airflow_run_id, json.dumps(summary),
                                      datetime.now(timezone.utc).replace(tzinfo=None)))
            cur.execute("commit")
        except Exception:
            cur.execute("rollback")
            raise
        return {"rows_for_interval": 1}
