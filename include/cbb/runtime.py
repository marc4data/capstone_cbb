"""Builds the services a DAG task needs from the environment. Backends are chosen here, not in DAG files (OP-25).

CBB_BACKEND=snowflake (default): call log and run log in Snowflake through one tagged connection per task (OP-20).
CBB_BACKEND=local: files under CBB_DATA_DIR / CBB_LOG_DIR, for tests and for working without Snowflake.
Landing is local files for now; the Iceberg landing replaces it (see include/cbb/iceberg).
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from cbb.airflow_common import tagged_connection
from cbb.api import BudgetGuard, CbbdClient, FileCallLog, SnowflakeCallLog
from cbb.config import load_config, require_env
from cbb.daily.landing import LocalLanding
from cbb.daily.runlog import FileRunLog, SnowflakeRunLog

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Services:
    client: CbbdClient
    landing: object
    run_log: object
    call_log: object


def data_dir(env=None) -> Path:
    return Path((env or os.environ).get("CBB_DATA_DIR") or ROOT / "data")


def make_landing(env=None):
    return LocalLanding(data_dir(env) / "landing")


@contextmanager
def services(*, dag: str, task: str, ds: str, run: str, backend: str | None = None, cfg=None, env=None, connect=None):
    """The client, landing and run log for one task. Opens (and closes) the tagged Snowflake connection if needed."""
    cfg, env = cfg or load_config(), env if env is not None else os.environ
    backend = backend or env.get("CBB_BACKEND", "snowflake")
    key, base = require_env("CBBD_API_KEY", env), require_env("CBBD_BASE_URL", env)
    if backend == "local":
        log = FileCallLog(Path(env.get("CBB_LOG_DIR") or ROOT / "logs") / "api_calls.jsonl")
        guard = BudgetGuard(lambda callers: log.month_to_date(callers), cfg["budget"])
        client = CbbdClient(key, base, log, guard, cfg["api"])
        yield Services(client, make_landing(env), FileRunLog(data_dir(env) / "ops" / "pipeline_run_log.json"), log)
        return
    if backend != "snowflake":
        raise ValueError(f"CBB_BACKEND must be 'snowflake' or 'local', got {backend!r}")
    from cbb.snowflake_conn import connect as sf_connect
    db, ops = require_env("SNOWFLAKE_DATABASE", env), require_env("SNOWFLAKE_SCHEMA_OPS", env)
    with tagged_connection(connect or sf_connect, dag=dag, task=task, ds=ds, run=run) as conn:
        log = SnowflakeCallLog(conn, db, ops)
        guard = BudgetGuard(lambda callers: log.month_to_date(callers), cfg["budget"])
        client = CbbdClient(key, base, log, guard, cfg["api"])
        yield Services(client, make_landing(env), SnowflakeRunLog(conn, db, ops), log)


def check_pool(client, cfg) -> dict:
    """Refuse to start when the shared monthly allowance is nearly used up. GET /info consumes no calls."""
    pool = client.pool()
    reserve = cfg["budget"]["pool_reserve"]
    if pool["remainingCalls"] < reserve:
        raise RuntimeError(f"Only {pool['remainingCalls']} calls left in the shared pool (reserve {reserve}); not starting.")
    return {"remaining": pool["remainingCalls"], "used": pool["usedCalls"], "limit": pool["monthlyLimit"]}


def catalog_properties(timeouts: dict, botocore_session=None, env=None) -> dict:
    """PyIceberg catalog properties with every network wait bounded (R-023): S3 through pyarrow, Glue through botocore."""
    env = env if env is not None else os.environ
    props = {"type": "glue", "warehouse": require_env("GLUE_WAREHOUSE", env),
             "client.region": env.get("AWS_DEFAULT_REGION") or "us-west-2",
             "s3.connect-timeout": str(timeouts["s3_connect_s"]), "s3.request-timeout": str(timeouts["s3_request_s"])}
    if botocore_session is not None:
        props["botocore_session"] = botocore_session
    return props


def glue_botocore_session(timeouts: dict):
    """A botocore session whose clients (the Glue catalog's) use the configured connect and read timeouts."""
    import botocore.session
    from botocore.config import Config
    session = botocore.session.get_session()
    session.set_default_client_config(Config(connect_timeout=timeouts["glue_connect_s"], read_timeout=timeouts["glue_read_s"]))
    return session


def make_catalog(env=None, cfg=None):
    """The Glue Iceberg catalog from the environment (class infrastructure: Glue in us-west-2, S3 warehouse)."""
    from pyiceberg.catalog import load_catalog
    timeouts = (cfg or load_config())["timeouts"]
    return load_catalog("glue", **catalog_properties(timeouts, glue_botocore_session(timeouts), env))


def iceberg_target(dataset: str, env=None) -> str:
    """`<namespace>.<prefix><dataset>`, lower case (Glue names are lower case)."""
    env = env if env is not None else os.environ
    from cbb.iceberg.wap import table_name
    return table_name(require_env("GLUE_ICEBERG_NAMESPACE", env).lower(), env.get("GLUE_TABLE_PREFIX", "raw_"), dataset)


def refresher(conn, env=None):
    """fn(target) that refreshes one Iceberg table in the Glue-linked Snowflake database. `target` is `namespace.table`."""
    from cbb import queries
    env = env if env is not None else os.environ
    db = require_env("GLUE_ICEBERG_DATABASE", env)

    def refresh(target: str):
        namespace, table = target.split(".", 1)
        conn.cursor().execute(queries.refresh_iceberg(db, namespace, table))
    return refresh


@contextmanager
def refresh_session(*, dag: str, task: str, ds: str, run: str, backend: str | None = None, env=None, connect=None):
    """Yields the refresh function for the publish task (tagged connection, OP-20), or None for the local backend."""
    env = env if env is not None else os.environ
    backend = backend or env.get("CBB_BACKEND", "snowflake")
    if backend == "local":
        yield None
        return
    if backend != "snowflake":
        raise ValueError(f"CBB_BACKEND must be 'snowflake' or 'local', got {backend!r}")
    from cbb.snowflake_conn import connect as sf_connect
    with tagged_connection(connect or sf_connect, dag=dag, task=task, ds=ds, run=run) as conn:
        yield refresher(conn, env)
