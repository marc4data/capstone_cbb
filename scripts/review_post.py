"""Human review from the command line: reject queued posts. The reason is logged, and a rejected post frees its weekly slot.

    PYTHONPATH=include .venv-dev/bin/python scripts/review_post.py --series slate --reason "..."
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "include"))

from cbb import queries  # noqa: E402
from cbb.airflow_common import tagged_connection  # noqa: E402
from cbb.config import require_env  # noqa: E402
from cbb.snowflake_conn import connect  # noqa: E402


def main(argv=None) -> None:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", required=True)
    ap.add_argument("--reason", required=True)
    args = ap.parse_args(argv)
    db, ops = require_env("SNOWFLAKE_DATABASE"), require_env("SNOWFLAKE_SCHEMA_OPS")
    run_id = f"manual-{uuid.uuid4()}"
    with tagged_connection(connect, dag="manual", task="review_post", ds=date.today().isoformat(), run=run_id) as conn:
        cur = conn.cursor()
        cur.execute(queries.queued_posts(db, ops), (args.series,))
        posts = cur.fetchall()
        for post_id, series in posts:
            cur.execute(queries.reject_post(db, ops), (post_id,))
            decision = {"post_id": post_id, "reason": args.reason}
            cur.execute(queries.insert_action(db, ops),
                        (run_id, datetime.now(timezone.utc).replace(tzinfo=None), series, json.dumps({"dag": "manual"}),
                         json.dumps(decision), "human_review", "rejected", "", "", 0, 0))
            print(series, post_id, "rejected")
    print(f"{len(posts)} post(s) rejected")


if __name__ == "__main__":
    main()
