"""cbb_weekly_agent: the five weekly post series (AG-01). Each task starts the agent for one series.

The agent lives in .venv-dev (include/cbb/agent) and reaches data only through the MCP server, so this file only wires
tasks, the same way cbb_daily runs dbt (REQUIREMENTS.md section 8.1).
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pendulum
from airflow.sdk import Asset, Param, dag, get_current_context, task
from airflow.exceptions import AirflowSkipException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))

from cbb.airflow_common import DAILY_LOADED, RUN_DS  # noqa: E402
from cbb.config import load_config  # noqa: E402
from cbb.alerts import on_task_failure  # noqa: E402

CFG = load_config()
AGENT = CFG["agent"]

DOC = """
### cbb_weekly_agent

One post series per day, queued for human review in `ops.post_queue`; nothing is posted anywhere.

| task | UTC day |
|---|---|
""" + "\n".join(f"| agent_{s} | {d} |" for s, d in AGENT["series_days_utc"].items()) + """

It starts when a `cbb_daily` run succeeds (the `cbb_daily_loaded` asset), so it never drafts from a load that failed;
the run date is the day it starts. A `cbb_daily` run started by hand starts it too. Each task: `gate_status`
(a blocked series logs `skipped_data_quality` and writes no post), `get_candidates`, one Claude draft, `queue_post`
(footnotes checked, redrafted at most twice), `log_action`. A series already queued this ISO week is not queued again.
**Every task that runs spends the class Claude credential**, so the DAG is created paused. Run parameter: `all_series`
runs all five whatever the day.
"""


@task
def agent_series(run_ds, series, all_series):
    from cbb.agent import airflow_step
    day = date.fromisoformat(run_ds).strftime("%A").lower()
    if not all_series and AGENT["series_days_utc"][series] != day:
        raise AirflowSkipException(f"{series} runs on {AGENT['series_days_utc'][series]}, this run is {day}")
    ti = get_current_context()["ti"]
    return airflow_step.run(series, dag=ti.dag_id, task=ti.task_id, ds=run_ds, run=ti.run_id, timeout_s=AGENT["timeout_s"])


@task(trigger_rule="none_failed")
def record_run(run_ds, results):
    from cbb import runtime
    ti = get_current_context()["ti"]
    summary = {"series": {r["series"]: r for r in results if r}}
    with runtime.services(dag=ti.dag_id, task=ti.task_id, ds=run_ds, run=ti.run_id) as svc:
        return svc.run_log.record(ti.dag_id, run_ds, f"{run_ds}T00:00:00Z", ti.run_id, summary)


@dag(
    dag_id="cbb_weekly_agent",
    description="Draft the week's five post series from the validated content marts and queue them for review.",
    doc_md=DOC,
    schedule=[Asset(DAILY_LOADED)],
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,  # A missed week is not made up: the marts only describe today.
    is_paused_upon_creation=True,  # Every run spends the class Claude credential; Marc unpauses.
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=1),
    render_template_as_native_obj=True,
    params={"all_series": Param(False, type="boolean", description="Run all five series, whatever the day.")},
    default_args={
        "owner": "data-engineering",
        "on_failure_callback": on_task_failure,
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
        "retry_exponential_backoff": True,
        "max_retry_delay": timedelta(minutes=15),
        "execution_timeout": timedelta(minutes=15),
    },
    tags=["cbb", "agent", "weekly"],
)
def cbb_weekly_agent():
    results = [agent_series.override(task_id=f"agent_{s}")(RUN_DS, s, "{{ params.all_series }}") for s in AGENT["series_days_utc"]]
    record_run(RUN_DS, results)


cbb_weekly_agent()
