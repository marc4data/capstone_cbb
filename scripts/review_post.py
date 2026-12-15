"""Human review from the command line (the app's Approve and Reject buttons call the same function). A rejection frees the
series' weekly slot.

    PYTHONPATH=include .venv-dev/bin/python scripts/review_post.py --series slate --reason "..."
    PYTHONPATH=include .venv-dev/bin/python scripts/review_post.py --post-id <id> --decision approve
"""
from __future__ import annotations

import argparse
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
from cbb.review import DECISIONS, review_post  # noqa: E402
from cbb.snowflake_conn import connect  # noqa: E402


def main(argv=None) -> None:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", help="reject every ready_for_review post of this series")
    ap.add_argument("--post-id", help="review this one post")
    ap.add_argument("--decision", choices=sorted(DECISIONS), default="reject")
    ap.add_argument("--reason", default="")
    args = ap.parse_args(argv)
    if bool(args.series) == bool(args.post_id):
        ap.error("give --series or --post-id")
    db, ops = require_env("SNOWFLAKE_DATABASE"), require_env("SNOWFLAKE_SCHEMA_OPS")
    with tagged_connection(connect, dag="manual", task="review_post", ds=date.today().isoformat(), run=f"manual-{uuid.uuid4()}") as conn:
        cur = conn.cursor()
        if args.post_id:
            ids = [args.post_id]
        else:
            cur.execute(queries.queued_posts(db, ops), (args.series,))
            ids = [r[0] for r in cur.fetchall()]
        for post_id in ids:
            print(review_post(cur, db, ops, post_id, args.decision, args.reason, source="manual"))
    print(f"{len(ids)} post(s) reviewed")


if __name__ == "__main__":
    main()
