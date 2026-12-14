"""Snowflake DDL for the raw Iceberg tables, derived from the same per-dataset schema and partition spec PyIceberg writes.

Why Snowflake creates them: tables that PyIceberg creates in Glue never appear in the catalog-linked database, but a table
Snowflake creates is visible to PyIceberg, accepts its writes, and shows them after `alter iceberg table ... refresh`
(proved in claude_work/reports/cbb-main-R-005-report.md). PyIceberg stays the writer (write-audit-publish).
"""
from __future__ import annotations

from pyiceberg.types import DateType, IntegerType, LongType, StringType, TimestampType

from cbb import queries
from cbb.iceberg import datasets

_SNOWFLAKE_TYPE = {DateType: "DATE", IntegerType: "INT", LongType: "BIGINT", TimestampType: "TIMESTAMP_NTZ(6)", StringType: "STRING"}


def create_statement(database: str, namespace: str, table: str, dataset: str) -> str:
    cols = ", ".join(f'"{f.name}" {_SNOWFLAKE_TYPE[type(f.field_type)]}{" NOT NULL" if f.required else ""}' for f in datasets.fields(dataset))
    part = ", ".join(f'"{n}"' for n in datasets.spec(dataset).partition)
    return (f"create iceberg table if not exists {queries.iceberg_fqn(database, namespace, table)} ({cols})"
            + (f" partition by ({part})" if part else ""))
