"""OP-23: every DAG in dags/ imports and carries the reference defaults. Runs the probe with the Airflow interpreter (.venv,
owned by Astro); skipped where that interpreter is not present."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from cbb.airflow_common import DAILY_LOADED, RANKINGS_LOADED, WEEK_LOADED
from cbb.config import load_config

ROOT = Path(__file__).resolve().parents[1]
AIRFLOW_PYTHON = ROOT / ".venv" / "bin" / "python"


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    if not AIRFLOW_PYTHON.exists():
        pytest.skip("no .venv (Astro/Airflow interpreter)")
    home = tmp_path_factory.mktemp("af_home")
    env = {**os.environ, "AIRFLOW_HOME": str(home), "AIRFLOW__CORE__LOAD_EXAMPLES": "False", "PYTHONPATH": str(ROOT / "include"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([str(AIRFLOW_PYTHON), str(ROOT / "tests" / "dag_probe.py"), str(ROOT / "dags")], capture_output=True, text=True, env=env, timeout=300)
    line = next((l for l in done.stdout.splitlines() if l.startswith("PROBE_JSON=")), None)
    assert line, f"probe printed no result:\n{done.stdout[-800:]}\n{done.stderr[-800:]}"
    return json.loads(line.removeprefix("PROBE_JSON="))


def test_every_dag_imports_without_errors(probe):
    assert probe["import_errors"] == {}
    assert {"cbb_daily", "cbb_weekly_agent", "cbb_daily_agent", "cbb_movers_agent", "cbb_rankings_weekly", "cbb_saturday_live", "cbb_publish"} <= set(probe["dags"])


def test_every_dag_carries_the_reference_defaults(probe):
    for dag_id, d in probe["dags"].items():
        assert d["is_paused_upon_creation"] is True, dag_id
        assert d["max_active_runs"] == 1, dag_id
        assert d["catchup"] is False, dag_id                          # set explicitly: past dates are backfilled on purpose
        assert d["dagrun_timeout"], dag_id
        assert d["retries"] == 2 and d["retry_exponential_backoff"] is True, dag_id
        assert d["max_retry_delay"] and d["execution_timeout"], dag_id
        assert d["doc_md"] is True and d["start_date_utc"] is True, dag_id
        assert d["task_count"] > 0, dag_id


def test_cbb_daily_runs_on_the_configured_cron(probe):
    assert probe["dags"]["cbb_daily"]["schedule"] == load_config()["daily"]["schedule_cron"]


def test_each_agent_starts_from_the_asset_of_its_trigger(probe):
    dags = probe["dags"]
    assert dags["cbb_weekly_agent"]["schedule_assets"] == [WEEK_LOADED]
    assert dags["cbb_daily_agent"]["schedule_assets"] == [DAILY_LOADED]
    assert dags["cbb_movers_agent"]["schedule_assets"] == [RANKINGS_LOADED]


def test_the_assets_are_updated_only_where_the_prompt_says(probe):
    """GUARDS (R-052): the week asset only by the week_complete task of cbb_daily (which skips on other days); the rankings asset
    only by the last task of the Monday DAG; the hourly Saturday DAG updates no asset and is scheduled on none."""
    dags = probe["dags"]
    assert sorted(dags["cbb_daily"]["outlets"]) == sorted([DAILY_LOADED, WEEK_LOADED])
    assert dags["cbb_daily"]["task_outlets"] == {"record_run": [DAILY_LOADED], "week_complete": [WEEK_LOADED]}
    assert dags["cbb_daily"]["upstream"]["week_complete"] == ["record_run"]
    assert dags["cbb_rankings_weekly"]["task_outlets"] == {"rankings_loaded": [RANKINGS_LOADED]}
    assert dags["cbb_rankings_weekly"]["upstream"]["rankings_loaded"] == ["dbt_test", "wait_for_poll"]
    for dag_id in ("cbb_saturday_live", "cbb_weekly_agent", "cbb_daily_agent", "cbb_movers_agent", "cbb_publish"):
        assert dags[dag_id]["outlets"] == [], dag_id
    assert dags["cbb_saturday_live"]["schedule_assets"] == [] and dags["cbb_publish"]["schedule_assets"] == []   # R-057: it never starts a series


def test_the_new_schedules(probe):
    sat, rk = load_config()["agent"]["saturday_live"], load_config()["rankings"]
    assert load_config()["publish"]["cron"] in probe["dags"]["cbb_publish"]["schedule"]
    assert sat["cron"] in probe["dags"]["cbb_saturday_live"]["schedule"] and rk["cron"] in probe["dags"]["cbb_rankings_weekly"]["schedule"]
