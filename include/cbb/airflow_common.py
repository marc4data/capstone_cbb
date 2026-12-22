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

# R-052: cbb_daily updates this asset only on the run that holds Saturday's last final (the Sunday 12:00 UTC run); the weekly
# series start from it. cbb_rankings_weekly updates the second one only when a new poll week arrived; movers starts from it.
WEEK_LOADED = "cbb_week_loaded"
RANKINGS_LOADED = "cbb_rankings_loaded"


HOURLY_DAGS = {"cbb_saturday_live"}      # R-054: one run-log row per hour, not per day


FREQUENT_DAGS = {"cbb_publish"}          # R-057: every ten minutes; one run-log row per run's minute, so a rerun of the same run replaces its row


def interval_key(dag_id: str, ds: str, run_after=None) -> str:
    """The run log's interval key for a run: the day for a daily DAG, the hour for an hourly one. record_run and the failure callback
    must agree on it, so a failed row is replaced by the later success of the same run (R-047)."""
    if dag_id in FREQUENT_DAGS and run_after is not None:
        return run_after.strftime("%Y-%m-%dT%H:%M:00Z")
    if dag_id in HOURLY_DAGS and run_after is not None:
        return run_after.strftime("%Y-%m-%dT%H:00:00Z")
    return f"{ds}T00:00:00Z"
