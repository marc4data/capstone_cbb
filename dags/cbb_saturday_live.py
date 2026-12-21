"""cbb_saturday_live: the hourly "Saturday so far" post (R-054). Light data: one CBBD call, one ops table, one agent run per hour.

It never touches `cbb_daily_loaded` or `cbb_week_loaded`; the weekly series have their own trigger. Wires tasks only.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import dag, get_current_context, task
from airflow.timetables.trigger import CronTriggerTimetable

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))

from cbb.agent.dag_parts import agent_default_args  # noqa: E402
from cbb.airflow_common import RUN_DS, interval_key  # noqa: E402
from cbb.alerts import on_task_failure  # noqa: E402
from cbb.config import load_config  # noqa: E402

CFG = load_config()
SAT = CFG["agent"]["saturday_live"]

DOC = f"""
### cbb_saturday_live

Hourly on Saturdays, `{SAT['cron']}` ({SAT['timezone']}): from the hour before the first tip-off to the hour after the last
expected final. Light data, as chosen for R-054: no Iceberg and no dbt.

1. **snapshot**: one CBBD `games` call for the Pacific day, stored in `ops.saturday_games` (one row per game per hour).
2. **agent_saturday_live**: drafts "Saturday so far" (finals since the last post, upsets, close games in progress) through the MCP
   server like every other series, and queues it for review. Its gate checks the **snapshot's age** (limit
   {SAT['max_snapshot_age_min']} minutes), not the daily run. One post per hour: a rejected post frees its slot.
3. **record_run**: the run log row of this hour.

This DAG never updates the assets `cbb_daily_loaded` or `cbb_week_loaded`, so it cannot start the weekly series. Spends one CBBD
call and, when there is something new, the class Claude credential: the DAG is created paused.
"""


def _ctx():
    ti = get_current_context()["ti"]
    return ti.dag_id, ti.task_id, ti.run_id


def _hour_utc() -> str:
    """The run's hour as an ISO instant (the run's logical date): the post's `scheduled_for`, which keys its period."""
    ctx = get_current_context()
    return (ctx.get("logical_date") or ctx["dag_run"].run_after).strftime("%Y-%m-%dT%H:00:00Z")


@task
def snapshot(run_ds):
    from datetime import datetime
    from cbb import runtime
    from cbb.airflow_common import tagged_connection, run_tag
    from cbb.live import saturday
    from cbb.rules import pacific
    from cbb.snowflake_conn import connect
    dag_id, task_id, run_id = _ctx()
    hour = datetime.fromisoformat(_hour_utc().replace("Z", "+00:00"))
    day = pacific(hour).date()                                     # the Pacific day of this run, not the UTC `ds` (the 11 PM run is UTC Sunday)
    with runtime.services(dag=dag_id, task=task_id, ds=run_ds, run=run_id) as svc:
        with tagged_connection(connect, dag=dag_id, task=task_id, ds=run_ds, run=run_id) as conn:
            return saturday.take(svc.client, conn, day, run_id, run_tag(dag_id, task_id, run_ds, run_id),
                                 os.environ["SNOWFLAKE_DATABASE"], os.environ["SNOWFLAKE_SCHEMA_OPS"])


@task
def agent_saturday_live(run_ds, snap):
    from cbb.agent import airflow_step
    dag_id, task_id, run_id = _ctx()
    return airflow_step.run("saturday_live", dag=dag_id, task=task_id, ds=run_ds, run=run_id, timeout_s=CFG["agent"]["timeout_s"],
                            scheduled_for=_hour_utc())


@task(trigger_rule="none_failed")
def record_run(run_ds, snap, posted):
    from cbb import runtime
    ctx = get_current_context()
    dag_id, task_id, run_id = _ctx()
    key = interval_key(dag_id, run_ds, ctx.get("logical_date") or ctx["dag_run"].run_after)
    with runtime.services(dag=dag_id, task=task_id, ds=run_ds, run=run_id) as svc:
        return svc.run_log.record(dag_id, run_ds, key, run_id, {"snapshot": snap, "post": posted})


@dag(
    dag_id="cbb_saturday_live",
    description="Saturdays, hourly: snapshot the day's games from CBBD and draft a 'Saturday so far' post.",
    doc_md=DOC,
    schedule=CronTriggerTimetable(SAT["cron"], timezone=SAT["timezone"]),
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=50),
    render_template_as_native_obj=True,
    default_args=agent_default_args(on_task_failure),
    tags=["cbb", "agent", "live"],
)
def cbb_saturday_live():
    snap = snapshot(RUN_DS)
    posted = agent_saturday_live(RUN_DS, snap)
    record_run(RUN_DS, snap, posted)


cbb_saturday_live()
