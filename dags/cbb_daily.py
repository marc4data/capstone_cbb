"""cbb_daily: land the previous UTC day plus a look-back window of CBBD data, audit it, record the run.

Follows ../w3d1_airflow/dags/dataexpert_course_search_pipeline.py (REQUIREMENTS.md section 8.1). This file only
wires tasks; the step logic is in include/cbb/daily/.
"""
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import Param, TaskGroup, dag, get_current_context, task

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))   # make include/cbb importable under any runner

from cbb.airflow_common import RUN_DS, run_tag  # noqa: E402
from cbb.config import load_config  # noqa: E402

CFG = load_config()
DAILY = CFG["daily"]

DOC = """
### cbb_daily

Lands the run date (a UTC day) plus a look-back window (default 3 days, to catch stat corrections, FR-05).

1. **plan**: the dates this run loads.
2. **extract**: one task per dataset. Windowed endpoints (games, games/media, games/teams, games/players, lines)
   are split in half whenever a response reaches the API's cap, plays/date is one call per UTC date,
   rankings is refreshed for the season.
3. **verify**: audits the landed batch (no null or duplicate keys, box scores present when games are).
4. **record_run**: replaces this date's row in the run log. Runs only after verify succeeds.

Every task is safe to rerun for the same `ds`: landing and the run log replace, never append. Every API call
carries a tag with the DAG, task, date and run, so a run can be joined across the call log and the run log.
Run parameter: `lookback_days`.
"""


def _ctx():
    ti = get_current_context()["ti"]
    return ti.dag_id, ti.task_id, ti.run_id


def _services(run_ds):
    from cbb import runtime
    dag_id, task_id, run_id = _ctx()
    return runtime.make_client(), runtime.make_landing(), run_id, run_tag(dag_id, task_id, run_ds, run_id)


@task
def plan(run_ds, lookback_days):
    from cbb.daily.window import daily_dates, season_of
    dates = daily_dates(run_ds, int(lookback_days))
    return {"ds": run_ds, "dates": [d.isoformat() for d in dates], "season": season_of(dates[-1])}


def _dates(plan_summary):
    from datetime import date
    return [date.fromisoformat(d) for d in plan_summary["dates"]]


@task
def extract_windowed(run_ds, plan_summary, dataset):
    from cbb.daily import extract
    client, landing, run_id, tag = _services(run_ds)
    item = next(i for i in DAILY["windowed"] if i["dataset"] == dataset)
    return extract.extract_windowed(item, _dates(plan_summary), client=client, landing=landing, ds=run_ds, run_id=run_id, tag=tag)


@task
def extract_per_date(run_ds, plan_summary, dataset):
    from cbb.daily import extract
    client, landing, run_id, tag = _services(run_ds)
    item = next(i for i in DAILY["per_date"] if i["dataset"] == dataset)
    return extract.extract_per_date(item, _dates(plan_summary), client=client, landing=landing, ds=run_ds, run_id=run_id, tag=tag)


@task
def extract_season_wide(run_ds, plan_summary, dataset):
    from cbb.daily import extract
    client, landing, run_id, tag = _services(run_ds)
    item = next(i for i in DAILY["season_wide"] if i["dataset"] == dataset)
    return extract.extract_season_wide(item, _dates(plan_summary), client=client, landing=landing, ds=run_ds, run_id=run_id, tag=tag)


@task
def verify(run_ds, extraction):
    from cbb import runtime
    from cbb.daily.verify import verify_batch
    return verify_batch(runtime.make_landing(), run_ds, DAILY)


@task
def record_run(run_ds, plan_summary, extraction, verification):
    from cbb import runtime
    summary = {"plan": plan_summary, "extraction": extraction, "verification": verification}
    dag_id, _, run_id = _ctx()
    return runtime.make_run_log().record(dag_id, run_ds, f"{run_ds}T00:00:00Z", run_id, summary)


@dag(
    dag_id="cbb_daily",
    description="Land yesterday's CBBD data plus a look-back window, audit it and record the run.",
    doc_md=DOC,
    schedule="@daily",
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
    record_run(RUN_DS, planned, results, verified)


cbb_daily()
