"""Load the raw files already pulled (explore/raw) into the Iceberg raw tables. No API calls. Resumable (FR-04).

  python scripts/load_raw.py --dry-run                     print the units and their source row counts
  python scripts/load_raw.py                               load every unit not yet in ops.iceberg_load_checkpoint
  python scripts/load_raw.py --datasets games plays_date   only these datasets
"""
import argparse
import os
import sys
import uuid
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cbbd_client import ROOT  # noqa: E402  (also loads .env)

from cbb import runtime  # noqa: E402
from cbb.airflow_common import run_tag, tagged_connection  # noqa: E402
from cbb.load import raw_loader  # noqa: E402
from cbb.snowflake_conn import connect  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--seasons", nargs="+", type=int, default=[2026, 2027])
ap.add_argument("--datasets", nargs="+")
ap.add_argument("--root", default=str(ROOT / "explore" / "raw"))
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()

if args.dry_run:
    total = 0
    for d in [d for d in raw_loader.ORDER if not args.datasets or d in args.datasets]:
        units, info = raw_loader.plan_units(args.root, d, args.seasons)
        n = sum(raw_loader.count_rows(f) for u in units for f in u["files"])
        total += n
        print(f"{d:22} {len(units):3} units  {n:>9} source rows  zero-row files skipped: {info['zero_row_files']}")
    print("total source rows", total)
    sys.exit(0)

run_id = "load-" + uuid.uuid4().hex[:8]
ds = date.today().isoformat()
tag = {"dag": "cbb_backfill", "task": "load_raw", "ds": ds, "run": run_id}
with tagged_connection(connect, **tag) as conn:
    db, ops = os.environ["SNOWFLAKE_DATABASE"], os.environ["SNOWFLAKE_SCHEMA_OPS"]
    summary = raw_loader.run(runtime.make_catalog(), raw_loader.SnowflakeCheckpoint(conn, db, ops), runtime.refresher(conn),
                             runtime.iceberg_target, args.root, args.seasons, run_id, tag, args.datasets)
print(summary)
