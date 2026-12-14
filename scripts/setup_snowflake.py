"""One-time Snowflake setup: the ops and raw schemas, the ops tables and the raw Iceberg tables. Only `create ... if not exists`.

  python scripts/setup_snowflake.py --dry-run   print the statements
  python scripts/setup_snowflake.py             run them
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cbbd_client import ROOT  # noqa: E402  (also loads .env)

from cbb import queries  # noqa: E402
from cbb.airflow_common import tagged_connection  # noqa: E402
from cbb.snowflake_conn import connect  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()
from cbb import runtime  # noqa: E402
from cbb.config import load_config  # noqa: E402
from cbb.daily import publish  # noqa: E402
from cbb.iceberg import ddl  # noqa: E402

stmts = queries.setup_statements(os.environ["SNOWFLAKE_DATABASE"], os.environ["SNOWFLAKE_SCHEMA_OPS"], os.environ["SNOWFLAKE_SCHEMA_RAW"])
# The raw Iceberg tables are created from Snowflake (PyIceberg-created tables never show up there), in the Glue-linked database.
for dataset in publish.datasets(load_config()["daily"]):
    namespace, table = runtime.iceberg_target(dataset).split(".", 1)
    stmts.append(ddl.create_statement(os.environ["GLUE_ICEBERG_DATABASE"], namespace, table))
for s in stmts:
    print(" ".join(s.split())[:150] + (" ..." if len(" ".join(s.split())) > 150 else ""))
if args.dry_run:
    sys.exit(0)
with tagged_connection(connect, dag="setup", task="setup_snowflake", ds=__import__("datetime").date.today().isoformat(), run="manual") as conn:
    cur = conn.cursor()
    for s in stmts:
        cur.execute(s)
    db, ops = os.environ["SNOWFLAKE_DATABASE"], os.environ["SNOWFLAKE_SCHEMA_OPS"]
    print("tables now in", f"{db}.{ops}:", [r[1] for r in cur.execute(f"show tables in schema {queries.ident(db)}.{queries.ident(ops)}").fetchall()])
