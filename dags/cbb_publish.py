"""cbb_publish: approved posts go to X through social_publisher (R-057). Wires tasks only; the rules are in include/cbb/publish.py.

Every ten minutes. Updates no asset and is started by none, so it can never start a weekly series.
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
PUB = CFG["publish"]

DOC = f"""
### cbb_publish

Every ten minutes (`{PUB['cron']}`): hands each **approved** post that is **due** to `social_publisher` (`publish-external`),
oldest first. Due is the later of the series' publish time and the approval, so a post goes out at its time, or within ten
minutes of approval if that time has passed. Only posts Marc approved in the reviewer app are ever sent, and only with the
SHA-256 of the exact approved text: soc refuses any other text.

**The switch:** `publish.live` in `include/cbb/config.yaml` is `{PUB['live']}`. While false, every hand-over is a **dry run**: the row
shows `dry_run` and the manifest that would have been sent. soc has its own off switch (`X_PUBLISH_ENABLED` in its `.env`), its
daily cap and its gap between posts: a refusal for those is `waiting`, not a failure. `outcome_unknown` is never sent again and
raises an alert.

The capstone holds no X token. Updates no asset.
"""


@task
def hand_over(run_ds):
    from datetime import datetime, timezone
    from cbb import alerts, publish
    from cbb.airflow_common import tagged_connection
    from cbb.snowflake_conn import connect
    ti = get_current_context()["ti"]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with tagged_connection(connect, dag=ti.dag_id, task=ti.task_id, ds=run_ds, run=ti.run_id) as conn:
        return publish.run_once(conn.cursor(), os.environ["SNOWFLAKE_DATABASE"], os.environ["SNOWFLAKE_SCHEMA_OPS"], CFG, now,
                                alert=alerts.post)


@task(trigger_rule="none_failed")
def record_run(run_ds, sent):
    from cbb import runtime
    ctx = get_current_context()
    ti = ctx["ti"]
    key = interval_key(ti.dag_id, run_ds, ctx.get("logical_date") or ctx["dag_run"].run_after)
    with runtime.services(dag=ti.dag_id, task=ti.task_id, ds=run_ds, run=ti.run_id) as svc:
        return svc.run_log.record(ti.dag_id, run_ds, key, ti.run_id, {"publish": sent})


@dag(
    dag_id="cbb_publish",
    description="Every 10 minutes: hand approved, due posts to social_publisher (dry run until publish.live is true).",
    doc_md=DOC,
    schedule=CronTriggerTimetable(PUB["cron"], timezone="America/Los_Angeles"),
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=9),
    render_template_as_native_obj=True,
    default_args={**agent_default_args(on_task_failure), "execution_timeout": timedelta(minutes=8)},
    tags=["cbb", "publish"],
)
def cbb_publish():
    record_run(RUN_DS, hand_over(RUN_DS))


cbb_publish()
