"""Builds the services a DAG task needs from the environment. Backends are chosen here, not in DAG files (OP-25).

Until Snowflake and Iceberg credentials are in place everything is local: file call log, local landing, file run log.
"""
from __future__ import annotations

import os
from pathlib import Path

from cbb.api import BudgetGuard, CbbdClient, FileCallLog
from cbb.config import load_config, require_env
from cbb.daily.landing import LocalLanding
from cbb.daily.runlog import FileRunLog

ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    return Path(os.environ.get("CBB_DATA_DIR") or ROOT / "data")


def make_client(cfg=None, environ=None):
    cfg = cfg or load_config()
    env = environ if environ is not None else os.environ
    log = FileCallLog(Path(env.get("CBB_LOG_DIR") or ROOT / "logs") / "api_calls.jsonl")
    guard = BudgetGuard(lambda callers: log.month_to_date(callers), cfg["budget"])
    client = CbbdClient(require_env("CBBD_API_KEY", env), require_env("CBBD_BASE_URL", env), log, guard, cfg["api"])
    return client


def make_landing():
    return LocalLanding(data_dir() / "landing")


def make_run_log():
    return FileRunLog(data_dir() / "ops" / "pipeline_run_log.json")
