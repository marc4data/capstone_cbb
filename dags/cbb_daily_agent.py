"""cbb_daily_agent: the daily digest and the Friday slate, started by every successful cbb_daily run. Wires tasks only."""
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import Asset, Param, dag

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))

from cbb.agent.dag_parts import CFG, agent_default_args, series_tasks  # noqa: E402
from cbb.airflow_common import DAILY_LOADED, RUN_DS  # noqa: E402
from cbb.alerts import on_task_failure  # noqa: E402
from cbb.rules import series_for  # noqa: E402

SERIES = series_for(DAILY_LOADED, CFG)

DOC = f"""
### cbb_daily_agent

Starts when a `cbb_daily` run succeeds (the `cbb_daily_loaded` asset, 12:00 UTC: 4 AM Pacific in winter). Series:

""" + "\n".join(f"- `{s}`: " + (f"only on {CFG['agent']['series'][s]['day']}s" if "day" in CFG["agent"]["series"][s] else "every day")
                for s in SERIES) + """

`digest` covers yesterday (Pacific). `slate` covers Friday to Sunday ahead and runs only on its day (the task skips on the
others). A series already queued for its period (the day, or the Friday) is not queued again. Each task spends the class Claude
credential, so the DAG is created paused. Run parameter: `all_series` runs every series whatever the day.
"""


@dag(
    dag_id="cbb_daily_agent",
    description="Draft yesterday's digest (every day) and the weekend slate (Fridays) and queue them for review.",
    doc_md=DOC,
    schedule=[Asset(DAILY_LOADED)],
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=True,  # Every run spends the class Claude credential; Marc unpauses.
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=1),
    render_template_as_native_obj=True,
    params={"all_series": Param(False, type="boolean", description="Run every series of this DAG, whatever the day.")},
    default_args=agent_default_args(on_task_failure),
    tags=["cbb", "agent", "daily"],
)
def cbb_daily_agent():
    series_tasks(RUN_DS, DAILY_LOADED, "{{ params.all_series }}")


cbb_daily_agent()
