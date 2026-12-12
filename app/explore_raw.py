"""Browse the raw CBBD files landed by scripts/pull_raw.py. Run: streamlit run app/explore_raw.py"""
import gzip
import json
from pathlib import Path

import pandas as pd
import streamlit as st

RAW = Path(__file__).resolve().parent.parent / "explore" / "raw"
MAX_ROWS = 20000

st.set_page_config(page_title="CBBD raw data", layout="wide")
st.title("CBBD raw data explorer")


@st.cache_data
def catalog():
    rows = []
    for d in sorted(p for p in RAW.iterdir() if p.is_dir() and not p.name.startswith("_")):
        files = sorted(d.glob("*.jsonl.gz"))
        rows.append({"dataset": d.name, "files": len(files), "MB (gz)": round(sum(f.stat().st_size for f in files) / 1e6, 2)})
    return pd.DataFrame(rows)


@st.cache_data
def load(files, limit):
    out, meta = [], {}
    for f in files:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                meta = {k: v for k, v in row.items() if k != "record"}
                rec = row["record"]
                out.append({"_file": Path(f).stem.replace(".jsonl", ""), **(rec if isinstance(rec, dict) else {"value": rec})})
                if len(out) >= limit:
                    return out, meta
    return out, meta


cat = catalog()
st.sidebar.header("Dataset")
st.sidebar.dataframe(cat, hide_index=True, width="stretch", height=420)
name = st.sidebar.selectbox("Open", cat["dataset"])
files = sorted((RAW / name).glob("*.jsonl.gz"), key=lambda f: -f.stat().st_size)   # biggest first: empty windows sink
mode = st.sidebar.radio("Files", ["one file", f"all files (first {MAX_ROWS:,} rows)"])
chosen = st.sidebar.selectbox("File", [f.name.replace(".jsonl.gz", "") for f in files]) if mode == "one file" else None
paths = [str(f) for f in files] if chosen is None else [str(RAW / name / f"{chosen}.jsonl.gz")]

rows, meta = load(tuple(paths), MAX_ROWS)
df = pd.DataFrame(rows)
st.subheader(f"{name}  ·  {len(df):,} rows loaded  ·  {len(files)} file(s)")
st.caption("Request: " + json.dumps({k: v for k, v in meta.items() if k in ("_source_endpoint", "_request_params", "_loaded_at_utc", "_run_id")}))

# nested values (dicts and lists) shown as JSON text in the grid; the Record tab shows them expanded
flat = df.copy()
for col in flat.columns:
    if flat[col].map(lambda v: isinstance(v, (dict, list))).any():
        flat[col] = flat[col].map(lambda v: json.dumps(v)[:200] if isinstance(v, (dict, list)) else v)

t1, t2, t3 = st.tabs(["Table", "Fields", "One record"])
with t1:
    q = st.text_input("Filter rows containing text")
    shown = flat[flat.astype(str).apply(lambda c: c.str.contains(q, case=False, na=False)).any(axis=1)] if q else flat
    st.dataframe(shown, width="stretch", height=560)
with t2:
    info = pd.DataFrame({
        "type": [", ".join(sorted({type(v).__name__ for v in df[c]})) for c in df.columns],
        "nulls": [int(df[c].isna().sum()) for c in df.columns],
        "distinct": [int(flat[c].astype(str).nunique()) for c in df.columns],
        "example": [str(flat[c].dropna().iloc[0])[:80] if flat[c].notna().any() else "" for c in df.columns],
    }, index=df.columns)
    st.dataframe(info, width="stretch", height=560)
with t3:
    i = st.number_input("Row", 0, max(len(df) - 1, 0), 0)
    st.json(json.loads(df.iloc[int(i)].to_json()) if len(df) else {})
