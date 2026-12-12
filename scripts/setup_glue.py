"""One-time: create the Glue namespace for the capstone (idempotent). It sits beside, not inside, your class namespace."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cbbd_client import ROOT  # noqa: E402  (loads .env)

from cbb import runtime  # noqa: E402

ns = os.environ["GLUE_ICEBERG_NAMESPACE"].lower()
cat = runtime.make_catalog()
existing = {n[0] for n in cat.list_namespaces()}
if ns in existing:
    print(f"namespace {ns!r} already exists; tables:", [t[1] for t in cat.list_tables(ns)])
else:
    cat.create_namespace(ns)
    print(f"created namespace {ns!r}")
