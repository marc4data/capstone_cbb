"""R-057, once: add the approval and publish columns to the live ops.post_queue, then pin the posts approved before this round.

`create table if not exists` adds nothing to a table that exists, so the live table needs the alters (they are idempotent).
Posts approved earlier get the SHA-256 of their current text and the time of their review from agent_action_log.

    PYTHONPATH=include .venv-dev/bin/python scripts/r057_migrate.py
"""
from __future__ import annotations

import sys
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "include"))

from cbb import queries  # noqa: E402
from cbb.airflow_common import tagged_connection  # noqa: E402
from cbb.config import require_env  # noqa: E402
from cbb.snowflake_conn import connect  # noqa: E402


def main() -> None:
    load_dotenv(ROOT / ".env")
    db, ops = require_env("SNOWFLAKE_DATABASE"), require_env("SNOWFLAKE_SCHEMA_OPS")
    with tagged_connection(connect, dag="manual", task="r057_migrate", ds=date.today().isoformat(), run=f"manual-{uuid.uuid4()}") as conn:
        cur = conn.cursor()
        for sql in queries.publish_columns(db, ops):
            cur.execute(sql)
        cur.execute(queries.backfill_approvals(db, ops))
        print("pinned", cur.rowcount, "previously approved post(s)")
        cur.execute(f"select post_id, series, approved_at_utc, approved_text_sha256 from {queries.ident(db)}.{queries.ident(ops)}.post_queue "
                    "where review_status = 'approved' order by approved_at_utc")
        for r in cur.fetchall():
            print(r)


if __name__ == "__main__":
    main()
