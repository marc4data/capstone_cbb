"""cbb_movers_agent: the ranking movers post, started when the Monday poll is loaded. Wires tasks only."""
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import Asset, Param, dag

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))

from cbb.agent.dag_parts import CFG, agent_default_args, series_tasks  # noqa: E402
from cbb.airflow_common import RANKINGS_LOADED, RUN_DS  # noqa: E402
from cbb.alerts import on_task_failure  # noqa: E402

DOC = """
### cbb_movers_agent

Scheduled on the asset `cbb_rankings_loaded`, which `cbb_rankings_weekly` updates only when a new poll week arrived (Monday
afternoon Pacific). It drafts the `movers` series from the validated ranking marts. One post per poll week; a rejected post
frees its slot. Spends the class Claude credential, so the DAG is created paused.
"""


@dag(
    dag_id="cbb_movers_agent",
    description="Draft the ranking movers post for the new poll and queue it for review.",
    doc_md=DOC,
    schedule=[Asset(RANKINGS_LOADED)],
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=1),
    render_template_as_native_obj=True,
    params={"all_series": Param(False, type="boolean", description="Run the series whatever the day.")},
    default_args=agent_default_args(on_task_failure),
    tags=["cbb", "agent", "rankings"],
)
def cbb_movers_agent():
    series_tasks(RUN_DS, RANKINGS_LOADED, "{{ params.all_series }}")


cbb_movers_agent()
