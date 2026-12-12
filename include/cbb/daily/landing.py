"""Where daily raw data lands. LocalLanding writes files now; an Iceberg WAP landing replaces it later.

Both keep the FR-02 columns on every row and are idempotent per (dataset, ds, unit): a rerun replaces.
"""
from __future__ import annotations

import gzip
import json
from datetime import datetime, timezone
from pathlib import Path


class LocalLanding:
    def __init__(self, root):
        self.root = Path(root)

    def path(self, dataset: str, ds: str, unit: str) -> Path:
        return self.root / dataset / f"ds={ds}" / f"{unit}.jsonl.gz"

    def write(self, dataset: str, ds: str, unit: str, endpoint: str, params: dict, rows: list, run_id: str, tag: str = "") -> dict:
        meta = {"_loaded_at_utc": datetime.now(timezone.utc).isoformat(), "_run_id": run_id, "_tag": tag,
                "_source_endpoint": endpoint, "_request_params": json.dumps(params, sort_keys=True)}
        path = self.path(dataset, ds, unit)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps({**meta, "record": row}) + "\n")
        tmp.replace(path)                       # atomic: a rerun replaces, never appends
        return {"dataset": dataset, "unit": unit, "rows": len(rows), "path": str(path)}

    def read_units(self, dataset: str, ds: str) -> dict[str, list[dict]]:
        """{unit: rows} for one dataset and run date, one entry per landed file."""
        out = {}
        for path in sorted((self.root / dataset / f"ds={ds}").glob("*.jsonl.gz")):
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                out[path.name.removesuffix(".jsonl.gz")] = [json.loads(line)["record"] for line in fh]
        return out

    def read_envelopes(self, dataset: str, ds: str) -> list[dict]:
        """Every landed row with its FR-02 columns and the unit (file) it came from."""
        out = []
        for path in sorted((self.root / dataset / f"ds={ds}").glob("*.jsonl.gz")):
            unit = path.name.removesuffix(".jsonl.gz")
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                out += [{**json.loads(line), "_unit": unit} for line in fh]
        return out

    def read(self, dataset: str, ds: str) -> list[dict]:
        out = []
        for path in sorted((self.root / dataset / f"ds={ds}").glob("*.jsonl.gz")):
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                out += [json.loads(line)["record"] for line in fh]
        return out
