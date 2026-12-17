"""OP-12: post a failure alert to a Slack-compatible webhook. Never raises: a broken alert must not hide the failure."""
from __future__ import annotations

import json
import logging
import os
import urllib.request

log = logging.getLogger(__name__)

APP_DQ_URL = "http://localhost:8601/Data_quality"


def alert_text(dag_id: str, task_id: str, run_id: str, ds: str, try_number: int, log_url: str, error: str) -> str:
    return (f":red_circle: *{dag_id}* failed at `{task_id}` (try {try_number})\n"
            f"ds {ds} · run `{run_id}`\n"
            f"{error[:300]}\n"
            f"<{log_url}|Task log> · <{APP_DQ_URL}|Data quality page>")


def post(text: str, url: str | None = None, timeout_s: int = 10) -> bool:
    url = os.environ.get("ALERT_WEBHOOK_URL", "") if url is None else url
    if not url:
        log.info("ALERT_WEBHOOK_URL is empty; alert skipped")
        return False
    body = json.dumps({"text": text}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return resp.status == 200
    except Exception:
        log.exception("alert post failed")
        return False


def on_task_failure(context) -> None:
    """Airflow on_failure_callback: runs once, after a task's last try fails."""
    try:
        ti = context["ti"]
        ds = context.get("ds") or context["dag_run"].run_after.strftime("%Y-%m-%d")
        post(alert_text(ti.dag_id, ti.task_id, ti.run_id, ds, ti.try_number, ti.log_url, str(context.get("exception"))))
    except Exception:
        log.exception("failure callback failed")