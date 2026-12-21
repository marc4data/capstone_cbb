"""cbb_daily: land the previous UTC day plus a look-back window of CBBD data, audit it, record the run.

Follows ../w3d1_airflow/dags/dataexpert_course_search_pipeline.py (REQUIREMENTS.md section 8.1). This file only
wires tasks; the step logic is in include/cbb/daily/.
"""
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.exceptions import AirflowSkipException
from airflow.sdk import Asset, Param, TaskGroup, dag, get_current_context, task

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))   # make include/cbb importable under any runner

from cbb.airflow_common import DAILY_LOADED, RUN_DS, WEEK_LOADED, run_tag  # noqa: E402
from cbb.config import load_config  # noqa: E402
from cbb.alerts import on_task_failure  # noqa: E402
CFG = load_config()
DAILY = CFG["daily"]

DOC = """
### cbb_daily

Runs at 12:00 UTC (`daily.schedule_cron`: 4 AM Pacific in winter, 5 AM in summer), after the night's games. The run of
12-15 has `ds` 12-15 and, with the 3-day look-back, loads 12-12 to 12-15 plus 7 days forward; last US evening's games
(12-15 00:00 to 08:00 UTC) are over by then. A successful run updates `cbb_daily_loaded`, which starts `cbb_daily_agent`
(the daily digest, and the Friday slate). The Sunday run also updates `cbb_week_loaded` (task `week_complete`), which starts
`cbb_weekly_agent`: Saturday's last tip-off is at most 21:00 Pacific (05:00 UTC Sunday), so that load holds every Saturday final.

Lands the run date (a UTC day) plus a look-back window (default 3 days, to catch stat corrections, FR-05).

1. **plan**: the dates this run loads.
2. **extract**: one task per dataset. Windowed endpoints (games, games/media, games/teams, games/players, lines)
   are split in half whenever a response reaches the API's cap, plays/date is one call per UTC date,
   rankings, player season stats, adjusted ratings and teams are refreshed for the season.
3. **verify**: audits the landed batch (no null or duplicate keys, box scores present when games are).
4. **publish**: write-audit-publish to Iceberg on Glue: stage each dataset on a private branch, audit the branches,
   then move `main` and refresh the tables in Snowflake. A failed audit leaves `main` unchanged.
5. **dbt**: `source freshness`, `dbt build` (staging, snapshots, facts, quarantine, validated mart, unit tests), then
   `dbt test` (the quality gate). A test that errors, or more than `dq.max_quarantined_share_pct` of games quarantined, fails the task.
6. **record_run**: replaces this date's row in the run log, with the dbt summary. Runs only after dbt succeeds.
7. **week_complete**: updates `cbb_week_loaded` on the Sunday run only (`agent.week_complete_run_day`); on every other day it
   skips, so no event is emitted and the weekly series do not start.

Every task is safe to rerun for the same `ds`: landing and the run log replace, never append. Every API call
carries a tag with the DAG, task, date and run, so a run can be joined across the call log and the run log.
Run parameter: `lookback_days`.
"""


def _ctx():
    ti = get_current_context()["ti"]
    return ti.dag_id, ti.task_id, ti.run_id


def _services(run_ds):
    """The task's services: client, landing, run log and tag. One tagged Snowflake connection per task (OP-20)."""
    from cbb import runtime
    dag_id, task_id, run_id = _ctx()
    return runtime.services(dag=dag_id, task=task_id, ds=run_ds, run=run_id), run_id, run_tag(dag_id, task_id, run_ds, run_id)


@task
def plan(run_ds, lookback_days):
    from cbb import runtime
    from cbb.daily.window import daily_dates, forward_dates, season_of
    dates = daily_dates(run_ds, int(lookback_days))
    forward = forward_dates(run_ds, int(DAILY.get("forward_days", 0)))
    ctx, _, _ = _services(run_ds)
    with ctx as svc:
        pool = runtime.check_pool(svc.client, CFG)
    return {"ds": run_ds, "dates": [d.isoformat() for d in dates],
            "forward_dates": [d.isoformat() for d in forward], "season": season_of(dates[-1]), "pool": pool}


def _dates(plan_summary):
    from datetime import date
    return [date.fromisoformat(d) for d in plan_summary["dates"]]


def _forward(plan_summary):
    from datetime import date
    return [date.fromisoformat(d) for d in plan_summary.get("forward_dates", [])]


def _extract(run_ds, plan_summary, dataset, kind, fn):
    ctx, run_id, tag = _services(run_ds)
    item = next(i for i in DAILY[kind] if i["dataset"] == dataset)
    with ctx as svc:
        extra = {"forward": _forward(plan_summary)} if kind == "windowed" else {}
        return fn(item, _dates(plan_summary), client=svc.client, landing=svc.landing, ds=run_ds, run_id=run_id, tag=tag, **extra)


@task
def extract_windowed(run_ds, plan_summary, dataset):
    from cbb.daily import extract
    return _extract(run_ds, plan_summary, dataset, "windowed", extract.extract_windowed)


@task
def extract_per_date(run_ds, plan_summary, dataset):
    from cbb.daily import extract
    return _extract(run_ds, plan_summary, dataset, "per_date", extract.extract_per_date)


@task
def extract_season_wide(run_ds, plan_summary, dataset):
    from cbb.daily import extract
    return _extract(run_ds, plan_summary, dataset, "season_wide", extract.extract_season_wide)


@task
def verify(run_ds, extraction):
    from cbb import runtime
    from cbb.daily.verify import verify_batch
    return verify_batch(runtime.make_landing(), run_ds, DAILY)


@task
def wap_stage(run_ds, plan_summary, verification):
    """Write the landed batch to a private Iceberg branch per table. main is not touched."""
    from cbb import runtime
    from cbb.daily import publish
    dag_id, task_id, run_id = _ctx()
    return publish.stage_all(runtime.make_catalog(), runtime.make_landing(), runtime.iceberg_target, run_ds, run_id, DAILY,
                             _dates(plan_summary), plan_summary["season"], _forward(plan_summary))


@task
def wap_audit(run_ds, staged):
    from cbb import runtime
    from cbb.daily import publish
    return publish.audit_all(runtime.make_catalog(), staged, runtime.iceberg_target("games"))


@task
def wap_publish(run_ds, staged, audited):
    """Promote the audited branches to main. Runs only after every audit passed."""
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
def dbt_freshness(run_ds, published):
    """DQ-07: source freshness (warn after 30 h, error after 54 h)."""
    return _run_dbt("freshness", run_ds)


@task
def dbt_build(run_ds, freshness):
    """Models, snapshots and unit tests. Builds quarantine_games and mart_validated_games."""
    return {"freshness": freshness, "build": _run_dbt("build", run_ds)}


@task
def dbt_test(run_ds, built):
    """Data tests (failing rows stored in the quarantine schema). Fails on an error-level test or too many quarantined games."""
    import os
    from airflow.exceptions import AirflowFailException
    from cbb import dbt_run
    from cbb.airflow_common import tagged_connection
    from cbb.snowflake_conn import connect
    try:
        summary = _run_dbt("test", run_ds)
        dag_id, task_id, run_id = _ctx()
        with tagged_connection(connect, dag=dag_id, task=task_id, ds=run_ds, run=run_id) as conn:
            def execute(sql):
                cur = conn.cursor()
                cur.execute(sql)
                return cur.fetchall()
            summary["quarantine"] = dbt_run.quarantine_summary(execute, os.environ["SNOWFLAKE_DATABASE"],
                                                               os.environ["DBT_SCHEMA_MARTS"], os.environ["DBT_SCHEMA_QUARANTINE"])
        dbt_run.check_quarantine_share(summary["quarantine"], CFG["dq"]["max_quarantined_share_pct"])
    except dbt_run.DbtTestsFailed as exc:
        raise AirflowFailException(str(exc)) from exc
    return {"freshness": built["freshness"], "build": built["build"], "test": summary}


@task(outlets=[Asset(DAILY_LOADED)])
def record_run(run_ds, plan_summary, extraction, verification, published, dbt_summary):
    ctx, run_id, _ = _services(run_ds)
    summary = {"plan": plan_summary, "extraction": extraction, "verification": verification, "published": published,
               "dbt": dbt_summary}
    dag_id, _, _ = _ctx()
    with ctx as svc:
        return svc.run_log.record(dag_id, run_ds, f"{run_ds}T00:00:00Z", run_id, summary)


@task(outlets=[Asset(WEEK_LOADED)])
def week_complete(run_ds, recorded):
    """The one place that decides whether this load closes a game week. A skipped task emits no asset event."""
    from cbb import rules
    if not rules.week_complete(run_ds, CFG):
        raise AirflowSkipException(f"{run_ds} is a {rules.weekday(run_ds)}: the game week is complete on the "
                                   f"{CFG['agent']['week_complete_run_day']} run")
    return {"ds": run_ds, "week_complete": True}


@dag(
    dag_id="cbb_daily",
    description="Land yesterday's CBBD data plus a look-back window, audit it and record the run.",
    doc_md=DOC,
    schedule=DAILY["schedule_cron"],
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,  # Past dates are loaded on purpose (backfill), not by the scheduler: every run spends API calls.
    is_paused_upon_creation=True,  # Nothing spends API calls until someone unpauses the DAG.
    max_active_runs=1,  # Runs share the landing folder and the shared API budget.
    dagrun_timeout=timedelta(hours=2),
    render_template_as_native_obj=True,  # So {{ params.lookback_days }} reaches tasks as an int.
    params={"lookback_days": Param(DAILY["lookback_days"], type="integer", minimum=0, maximum=14,
                                   description="Days before the run date to reload, to catch stat corrections.")},
    default_args={
        "owner": "data-engineering",
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
        "retry_exponential_backoff": True,
        "max_retry_delay": timedelta(minutes=15),
        "execution_timeout": timedelta(minutes=20),
        "on_failure_callback": on_task_failure,
    },
    tags=["cbb", "ingestion", "daily"],
)
def cbb_daily():
    planned = plan(RUN_DS, "{{ params.lookback_days }}")

    with TaskGroup("extract") as extract_group:
        results = []
        for item in DAILY["windowed"]:
            results.append(extract_windowed.override(task_id=f"extract_{item['dataset']}")(RUN_DS, planned, item["dataset"]))
        for item in DAILY["per_date"]:
            results.append(extract_per_date.override(task_id=f"extract_{item['dataset']}")(RUN_DS, planned, item["dataset"]))
        for item in DAILY["season_wide"]:
            results.append(extract_season_wide.override(task_id=f"extract_{item['dataset']}")(RUN_DS, planned, item["dataset"]))

    verified = verify(RUN_DS, results)
    planned >> extract_group
    with TaskGroup("publish"):
        staged = wap_stage(RUN_DS, planned, verified)
        audited = wap_audit(RUN_DS, staged)
        published = wap_publish(RUN_DS, staged, audited)
    with TaskGroup("dbt"):
        fresh = dbt_freshness(RUN_DS, published)
        built = dbt_build(RUN_DS, fresh)
        tested = dbt_test(RUN_DS, built)
    recorded = record_run(RUN_DS, planned, results, verified, published, tested)
    week_complete(RUN_DS, recorded)


cbb_daily()
