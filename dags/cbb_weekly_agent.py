"""cbb_weekly_agent: the weekly post series (AG-01), started by the end of the game week. Wires tasks only."""
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import Asset, Param, dag

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "include"))

from cbb.agent.dag_parts import CFG, agent_default_args, series_tasks  # noqa: E402
from cbb.airflow_common import RUN_DS, WEEK_LOADED  # noqa: E402
from cbb.alerts import on_task_failure  # noqa: E402
from cbb.rules import series_for  # noqa: E402

SERIES = series_for(WEEK_LOADED, CFG)

DOC = f"""
### cbb_weekly_agent

The series that cover the game week that ended with Saturday: {", ".join(SERIES)}. Posts are queued for human review in
`ops.post_queue`; nothing is posted anywhere.

It is scheduled on the asset `cbb_week_loaded`, which `cbb_daily` updates **only** on the run that holds Saturday's last final
(the Sunday 12:00 UTC run, 4 AM Pacific in winter), so a weekday Clear of `cbb_daily` does not start it. Each task: `gate_status`
(a blocked series logs `skipped_data_quality` and writes no post), `get_candidates`, one Claude draft, `queue_post` (footnotes
checked, redrafted at most twice), `log_action`. A series already queued for this game week (the Saturday it ends with) is not
queued again; a rejected post frees its slot. **Every task that runs spends the class Claude credential**, so the DAG is
created paused. Run parameter: `all_series` runs the series whatever the day.
"""


@dag(
    dag_id="cbb_weekly_agent",
    description="Draft the series for the game week that ended Saturday from the validated content marts and queue them for review.",
    doc_md=DOC,
    schedule=[Asset(WEEK_LOADED)],
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,  # A missed week is not made up: the marts only describe today.
    is_paused_upon_creation=True,  # Every run spends the class Claude credential; Marc unpauses.
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=1),
    render_template_as_native_obj=True,
    params={"all_series": Param(False, type="boolean", description="Run every series of this DAG, whatever the day.")},
    default_args=agent_default_args(on_task_failure),
    tags=["cbb", "agent", "weekly"],
)
def cbb_weekly_agent():
    series_tasks(RUN_DS, WEEK_LOADED, "{{ params.all_series }}")


cbb_weekly_agent()
