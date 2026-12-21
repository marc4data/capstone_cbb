"""cbb_rankings_weekly: Monday afternoon (Pacific), reload only the rankings once the new poll is there (R-055).

Wires tasks only; the steps are in include/cbb/rankings_run.py and reuse the cbb_daily write-audit-publish helpers.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pendulum
from airflow.exceptions import AirflowSkipException
from airflow.sdk import Asset, dag, get_current_context, task
from airflow.timetables.trigger import CronTriggerTimetable

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))

from cbb.airflow_common import RANKINGS_LOADED, RUN_DS  # noqa: E402
from cbb.alerts import on_task_failure  # noqa: E402
from cbb.config import load_config  # noqa: E402

CFG = load_config()
RK = CFG["rankings"]

DOC = f"""
### cbb_rankings_weekly

Mondays, first look at `{RK['cron']}` ({RK['timezone']}), then every {RK['poke_interval_min']} minutes for up to {RK['timeout_h']} hours.
The AP and Coaches polls are published Monday; the 12:00 UTC `cbb_daily` load runs before them, so the movers post waits for this DAG.

1. **wait_for_poll**: a sensor. Each look is one CBBD `rankings` call, compared with the newest poll dates in
   `dim_ranking_calendar`. If no new poll arrives before the timeout (a holiday week with no poll, R-038) the sensor ends the run
   *skipped*, not failed: nothing downstream runs, no alert, and `record_run` logs why.
2. **load_rankings**, **wap_stage**, **wap_audit**, **wap_publish**: only the `rankings` dataset, through write-audit-publish.
3. **dbt_build**, **dbt_test**: only the models that read the rankings (`stg_cbbd__rankings+`).
4. **rankings_loaded**: updates the asset `cbb_rankings_loaded` (which starts `cbb_movers_agent`) only if the calendar now holds a poll
   newer than before. 5. **record_run**: logs the outcome either way.
"""


def _ctx():
    ti = get_current_context()["ti"]
    return ti.dag_id, ti.task_id, ti.run_id


@task.sensor(poke_interval=RK["poke_interval_min"] * 60, timeout=RK["timeout_h"] * 3600, mode="reschedule", soft_fail=True)
def wait_for_poll(run_ds):
    from airflow.sdk import PokeReturnValue
    from cbb import rankings_run
    dag_id, task_id, run_id = _ctx()
    seen = rankings_run.look(run_ds, dag_id, task_id, run_id)
    return PokeReturnValue(is_done=bool(seen["new"]), xcom_value=seen)


@task
def load_rankings(run_ds, seen):
    from cbb import rankings_run
    dag_id, task_id, run_id = _ctx()
    return rankings_run.load(run_ds, dag_id, task_id, run_id)


@task
def wap_stage(run_ds, landed):
    from cbb import rankings_run, runtime
    from cbb.daily import publish
    from cbb.daily.window import season_of
    dag_id, task_id, run_id = _ctx()
    d = date.fromisoformat(run_ds)
    return publish.stage_all(runtime.make_catalog(), runtime.make_landing(), runtime.iceberg_target, run_ds, run_id,
                             rankings_run.subset_config(), [d], season_of(d))


@task
def wap_audit(run_ds, staged):
    from cbb import runtime
    from cbb.daily import publish
    return publish.audit_all(runtime.make_catalog(), staged, runtime.iceberg_target("games"))


@task
def wap_publish(run_ds, staged, audited):
    from cbb import runtime
    from cbb.daily import publish
    dag_id, task_id, run_id = _ctx()
    with runtime.refresh_session(dag=dag_id, task=task_id, ds=run_ds, run=run_id) as refresh:
        return publish.publish_all(runtime.make_catalog(), staged, refresh)


def _run_dbt(step, run_ds):
    from cbb import dbt_run
    dag_id, task_id, run_id = _ctx()
    return dbt_run.run_step(step, dag=dag_id, task=task_id, ds=run_ds, run=run_id, timeout_s=CFG["dbt"]["step_timeout_s"])


@task
def dbt_build(run_ds, published):
    return _run_dbt("rankings_build", run_ds)


@task
def dbt_test(run_ds, built):
    from airflow.exceptions import AirflowFailException
    from cbb import dbt_run
    try:
        return _run_dbt("rankings_test", run_ds)
    except dbt_run.DbtTestsFailed as exc:
        raise AirflowFailException(str(exc)) from exc


@task(outlets=[Asset(RANKINGS_LOADED)])
def rankings_loaded(run_ds, seen, tested):
    """The one place that decides the poll is new: the calendar must now hold a poll newer than the one it held before."""
    from cbb import rankings, rankings_run
    dag_id, task_id, run_id = _ctx()
    after = rankings_run.known(run_ds, dag_id, task_id, run_id)
    new = rankings.new_polls(after, seen["known"])
    if not new:
        raise AirflowSkipException(f"no new poll week in dim_ranking_calendar: before {seen['known']}, after {after}")
    return {"new_polls": new}


@task(trigger_rule="none_failed")
def record_run(run_ds, seen, loaded):
    """Logs the outcome. `seen` is None when the sensor timed out (skipped): no poll arrived, so the asset was not updated."""
    from cbb import runtime
    dag_id, task_id, run_id = _ctx()
    summary = ({"outcome": "new_poll", **loaded} if loaded else
               {"outcome": "no_new_poll", "reason": "no poll newer than the calendar's appeared before the sensor timed out, "
                                                    "or the load held none; the asset was not updated"})
    with runtime.services(dag=dag_id, task=task_id, ds=run_ds, run=run_id) as svc:
        return svc.run_log.record(dag_id, run_ds, f"{run_ds}T00:00:00Z", run_id, summary)


@dag(
    dag_id="cbb_rankings_weekly",
    description="Monday afternoon: wait for the new AP and Coaches polls, reload only the rankings, rebuild what reads them.",
    doc_md=DOC,
    schedule=CronTriggerTimetable(RK["cron"], timezone=RK["timezone"]),
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,  # A missed Monday is not made up: the next daily load holds the poll anyway.
    is_paused_upon_creation=True,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=RK["timeout_h"] + 2),
    render_template_as_native_obj=True,
    default_args={
        "owner": "data-engineering",
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
        "retry_exponential_backoff": True,
        "max_retry_delay": timedelta(minutes=15),
        "execution_timeout": timedelta(minutes=20),
        "on_failure_callback": on_task_failure,
    },
    tags=["cbb", "ingestion", "rankings"],
)
def cbb_rankings_weekly():
    seen = wait_for_poll(RUN_DS)
    landed = load_rankings(RUN_DS, seen)
    staged = wap_stage(RUN_DS, landed)
    audited = wap_audit(RUN_DS, staged)
    published = wap_publish(RUN_DS, staged, audited)
    built = dbt_build(RUN_DS, published)
    tested = dbt_test(RUN_DS, built)
    loaded = rankings_loaded(RUN_DS, seen, tested)
    record_run(RUN_DS, seen, loaded)


cbb_rankings_weekly()
