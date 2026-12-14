"""All SQL for the Snowflake ops schema (OP-25). Schema names come from the environment and are validated."""
from __future__ import annotations

import re

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")


def ident(name: str) -> str:
    """A safe, unquoted Snowflake identifier. Rejects anything else, so names can be placed in SQL text."""
    if not isinstance(name, str) or not _IDENT.match(name):
        raise ValueError(f"Not a valid Snowflake identifier: {name!r}")
    return name.upper()


_LOWER = re.compile(r"^[a-z_][a-z0-9_]*$")


def iceberg_fqn(database: str, namespace: str, table: str) -> str:
    """DATABASE."namespace"."table" for a table in the Glue-linked database. Glue names are lower case and must be quoted."""
    for part in (namespace, table):
        if not isinstance(part, str) or not _LOWER.match(part):
            raise ValueError(f"Not a valid Glue name (lower case letters, digits, underscore): {part!r}")
    return f'{ident(database)}."{namespace}"."{table}"'


def refresh_iceberg(database: str, namespace: str, table: str) -> str:
    """Make Snowflake read the table's newest `main` snapshot (written by PyIceberg, so Snowflake does not see it on its own)."""
    return f"alter iceberg table {iceberg_fqn(database, namespace, table)} refresh"


def setup_statements(database: str, ops_schema: str, raw_schema: str) -> list[str]:
    db, ops, raw = ident(database), ident(ops_schema), ident(raw_schema)
    return [
        f"create schema if not exists {db}.{ops}",
        f"create schema if not exists {db}.{raw}",
        # OP-01: one row per HTTP attempt to CBBD
        f"""create table if not exists {db}.{ops}.api_call_log (
            called_at_utc timestamp_ntz not null,
            endpoint      varchar       not null,
            params        varchar,
            status        number,
            latency_ms    number,
            run_id        varchar       not null,
            caller        varchar       not null,
            tag           varchar)""",
        # OP-22: one row per dag_id + interval_start_utc, replaced on every rerun
        f"""create table if not exists {db}.{ops}.pipeline_run_log (
            dag_id             varchar       not null,
            ds                 varchar       not null,
            interval_start_utc timestamp_ntz not null,
            airflow_run_id     varchar       not null,
            summary            variant       not null,
            recorded_at_utc    timestamp_ntz not null)""",
    ]


def insert_api_call(db: str, ops: str) -> str:
    return (f"insert into {ident(db)}.{ident(ops)}.api_call_log "
            "(called_at_utc, endpoint, params, status, latency_ms, run_id, caller, tag) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s)")


def count_api_calls(db: str, ops: str, callers: int = 0) -> str:
    sql = f"select count(*) from {ident(db)}.{ident(ops)}.api_call_log where called_at_utc >= %s"
    if callers:
        sql += " and caller in (" + ", ".join(["%s"] * callers) + ")"
    return sql


def delete_run(db: str, ops: str) -> str:
    return f"delete from {ident(db)}.{ident(ops)}.pipeline_run_log where dag_id = %s and interval_start_utc = %s"


def insert_run(db: str, ops: str) -> str:
    return (f"insert into {ident(db)}.{ident(ops)}.pipeline_run_log "
            "(dag_id, ds, interval_start_utc, airflow_run_id, summary, recorded_at_utc) "
            "select %s, %s, %s, %s, parse_json(%s), %s")
