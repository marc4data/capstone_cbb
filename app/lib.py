"""Shared by every page: the tagged Snowflake connection (OP-20, dag=app), cached queries (FR-52) and the failure message."""
from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "include"))
load_dotenv(ROOT / ".env")

from cbb.airflow_common import tagged_connection  # noqa: E402
from cbb.config import load_config  # noqa: E402
from cbb.snowflake_conn import connect  # noqa: E402

CFG = load_config()
_HELD: list = []


def env(name: str) -> str:
    return os.environ[name]


def names() -> dict:
    db = env("SNOWFLAKE_DATABASE")
    return {"db": db, "ops": f'{db}.{env("SNOWFLAKE_SCHEMA_OPS")}', "marts": f'{db}.{env("DBT_SCHEMA_MARTS")}',
            "quar": f'{db}.{env("DBT_SCHEMA_QUARANTINE")}', "ops_schema": env("SNOWFLAKE_SCHEMA_OPS"),
            "raw": f'{env("GLUE_ICEBERG_DATABASE")}."{env("GLUE_ICEBERG_NAMESPACE")}"',
            "prefix": os.environ.get("GLUE_TABLE_PREFIX", "raw_")}


@st.cache_resource(ttl=1500)
def connection(task: str):
    """One session per page, tagged {dag: app, task: <page>} before anything runs."""
    cm = tagged_connection(connect, dag="app", task=task, ds=date.today().isoformat(), run=f"app-{uuid.uuid4()}")
    conn = cm.__enter__()
    _HELD.append(cm)                                            # the context manager closes the session when collected: keep it alive
    return conn


def _frame(cur) -> pd.DataFrame:
    df = pd.DataFrame(cur.fetchall(), columns=[c[0].lower() for c in cur.description])
    for c in cur.description:                                   # whole numbers (ids, ranks) stay whole when some rows are blank
        if c.type_code == 0 and c.scale == 0:
            df[c[0].lower()] = df[c[0].lower()].astype("Int64")
    return df


@st.cache_data(ttl=60, show_spinner=False)
def _fast(task: str, sql: str, params: tuple) -> pd.DataFrame:
    cur = connection(task).cursor()
    cur.execute(sql, params)
    return _frame(cur)


@st.cache_data(ttl=900, show_spinner=False)
def _slow(task: str, sql: str, params: tuple) -> pd.DataFrame:
    cur = connection(task).cursor()
    cur.execute(sql, params)
    return _frame(cur)


def query(task: str, sql: str, params: tuple = (), slow: bool = False) -> pd.DataFrame:
    """Cached for 1 minute (15 for `slow`). A failure says why and stops the page."""
    try:
        return (_slow if slow else _fast)(task, sql, tuple(params))
    except Exception as err:                                    # noqa: BLE001 - anything from the connector is shown, not hidden
        st.error(f"Snowflake unreachable or the query failed: {str(err)[:400]}")
        st.stop()


def jsonish(value):
    if value is None or isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def season_of(day) -> int:
    """The CBBD season a date falls in: Nov 2026 to Apr 2027 is season 2027."""
    d = pd.Timestamp(day)
    return d.year + 1 if d.month >= 7 else d.year


def today_utc() -> date:
    """Stored times are UTC, so date filters default to the UTC day (it is already tomorrow in Pacific at night)."""
    return datetime.now(timezone.utc).date()


def start(title: str, task: str, caption: str = "") -> None:
    st.set_page_config(page_title=f"{title} · NCAA basketball pipeline", layout="wide")
    st.title(title)
    if caption:
        st.caption(caption)
    st.sidebar.caption(f"Reads Snowflake as dag=app, task={task}. Results are cached for 1–15 minutes.")
    if st.sidebar.button("Refresh now"):
        st.cache_data.clear()
        st.rerun()
