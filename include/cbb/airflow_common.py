"""Helpers every DAG shares, modelled on ../w3d1_airflow/dags/dataexpert_day2/course_search.py (OP-20, OP-24)."""
from __future__ import annotations

import json
import re
from contextlib import contextmanager
from datetime import date

# {{ ds }} is the run's logical date. In Airflow 3 a manual run can have no logical date and ds is then
# undefined, so fall back to the day the run was queued. Scheduled runs always render plain {{ ds }}.
RUN_DS = "{{ ds if ds is defined else dag_run.run_after.strftime('%Y-%m-%d') }}"

# R-043: cbb_daily updates this asset when a run succeeds, and cbb_weekly_agent is scheduled on it.
DAILY_LOADED = "cbb_daily_loaded"

_UNSAFE_TAG_CHARS = re.compile(r"[^A-Za-z0-9_.:@ -]")


def parse_ds(ds) -> date:
    """Validate the rendered {{ ds }} value."""
    try:
        return date.fromisoformat(ds)
    except (TypeError, ValueError):
        raise ValueError(f"Expected a YYYY-MM-DD run date, got {ds!r}") from None


def query_tag(**fields) -> str:
    """A JSON tag that attributes work to a DAG, task and date. Values are reduced to a safe character set."""
    return json.dumps({k: _UNSAFE_TAG_CHARS.sub("_", str(v)) for k, v in fields.items()}, separators=(",", ":"))


def run_tag(dag: str, task: str, ds: str, run: str) -> str:
    return query_tag(dag=dag, task=task, ds=ds, run=run)


@contextmanager
def tagged_connection(connect, *, dag: str, task: str, ds: str, run: str):
    """Open Snowflake through `connect()` and set the QUERY_TAG before anything else runs (OP-20).

    The only way DAG tasks may open Snowflake: no untagged connections in include/cbb.
    """
    parse_ds(ds)
    with connect() as conn:
        conn.cursor().execute(f"ALTER SESSION SET QUERY_TAG = '{run_tag(dag, task, ds, run)}'")
        yield conn
