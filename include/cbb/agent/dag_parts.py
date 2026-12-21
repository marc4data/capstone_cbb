"""Tasks the agent DAGs share (R-052). Imported by dags/ only, so it may import Airflow: it never runs in .venv-dev.

Each agent DAG starts the series of one trigger (config agent.series) and ends with an idempotent record_run (OP-22).
A series with a `day` skips on every other day: the DAG is started by the daily asset, so the rule lives here, in one place.
"""
from __future__ import annotations

from airflow.exceptions import AirflowSkipException
from airflow.sdk import get_current_context, task

from cbb.agent import airflow_step
from cbb.config import load_config
from cbb.rules import series_due, weekday

CFG = load_config()
AGENT = CFG["agent"]


@task
def agent_series(run_ds, series, all_series, scheduled_for=""):
    if not all_series and not series_due(series, run_ds, CFG):
        raise AirflowSkipException(f"{series} runs on {AGENT['series'][series]['day']}, this run is {weekday(run_ds)}")
    ti = get_current_context()["ti"]
    return airflow_step.run(series, dag=ti.dag_id, task=ti.task_id, ds=run_ds, run=ti.run_id, timeout_s=AGENT["timeout_s"],
                            scheduled_for=scheduled_for)


@task(trigger_rule="none_failed")
def record_run(run_ds, results):
    from cbb import runtime
    ti = get_current_context()["ti"]
    summary = {"series": {r["series"]: r for r in results if r}}
    with runtime.services(dag=ti.dag_id, task=ti.task_id, ds=run_ds, run=ti.run_id) as svc:
        return svc.run_log.record(ti.dag_id, run_ds, f"{run_ds}T00:00:00Z", ti.run_id, summary)


def series_tasks(run_ds, trigger: str, all_series):
    """One agent task per series of this trigger, then the run record. Returns the tasks (for wiring)."""
    from cbb.rules import series_for
    results = [agent_series.override(task_id=f"agent_{s}")(run_ds, s, all_series) for s in series_for(trigger, CFG)]
    return results, record_run(run_ds, results)


def agent_default_args(on_failure) -> dict:
    from datetime import timedelta
    return {"owner": "data-engineering", "on_failure_callback": on_failure, "retries": 2, "retry_delay": timedelta(minutes=2),
            "retry_exponential_backoff": True, "max_retry_delay": timedelta(minutes=15), "execution_timeout": timedelta(minutes=15)}
