"""Run by tests/test_dag_integrity.py with the Airflow interpreter (.venv): load every DAG in dags/ and print its settings as JSON."""
import json
import sys
from pathlib import Path

try:
    from airflow.dag_processing.dagbag import DagBag
except ImportError:                                      # older layout
    from airflow.models.dagbag import DagBag

folder = sys.argv[1]
bag = DagBag(dag_folder=folder, include_examples=False)
out = {"import_errors": {Path(k).name: v[:400] for k, v in bag.import_errors.items()}, "dags": {}}
for dag_id, dag in bag.dags.items():
    da = dag.default_args or {}
    out["dags"][dag_id] = {
        "is_paused_upon_creation": dag.is_paused_upon_creation, "max_active_runs": dag.max_active_runs, "catchup": dag.catchup,
        "dagrun_timeout": str(dag.dagrun_timeout) if dag.dagrun_timeout else None,
        "retries": da.get("retries"), "retry_exponential_backoff": da.get("retry_exponential_backoff"),
        "max_retry_delay": str(da.get("max_retry_delay")) if da.get("max_retry_delay") else None,
        "execution_timeout": str(da.get("execution_timeout")) if da.get("execution_timeout") else None,
        "doc_md": bool(dag.doc_md), "start_date_utc": bool(dag.start_date and dag.start_date.utcoffset() is not None and dag.start_date.utcoffset().total_seconds() == 0),
        "task_count": len(dag.tasks), "schedule": dag.timetable.summary,
        "schedule_assets": [a.name for _, a in dag.timetable.asset_condition.iter_assets()] if hasattr(dag.timetable, "asset_condition") else [],
        "outlets": sorted(o.name for t in dag.tasks for o in t.outlets),
        "task_outlets": {t.task_id: sorted(o.name for o in t.outlets) for t in dag.tasks if t.outlets},
        "upstream": {t.task_id: sorted(t.upstream_task_ids) for t in dag.tasks if t.task_id in ("week_complete", "rankings_loaded")}}
print("PROBE_JSON=" + json.dumps(out))
