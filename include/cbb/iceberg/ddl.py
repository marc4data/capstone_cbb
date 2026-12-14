"""Snowflake DDL for the raw Iceberg tables, derived from the same schema PyIceberg writes (wap.SCHEMA).

Why Snowflake creates them: tables that PyIceberg creates in Glue never appear in the catalog-linked database, but a
table Snowflake creates is visible to PyIceberg, accepts its writes, and shows them after `alter iceberg table ... refresh`
(proved in claude_work/reports/cbb-main-R-005-report.md). PyIceberg stays the writer (write-audit-publish).
"""
from __future__ import annotations

from pyiceberg.types import DateType, StringType, TimestampType

from cbb import queries
from cbb.iceberg import wap

_SNOWFLAKE_TYPE = {DateType: "DATE", TimestampType: "TIMESTAMP_NTZ(6)", StringType: "STRING"}


def create_statement(database: str, namespace: str, table: str) -> str:
    cols = ", ".join(f'"{f.name}" {_SNOWFLAKE_TYPE[type(f.field_type)]}{" NOT NULL" if f.required else ""}' for f in wap.SCHEMA.fields)
    part = ", ".join(f'"{wap.SCHEMA.find_field(pf.source_id).name}"' for pf in wap.PARTITION.fields)
    return f"create iceberg table if not exists {queries.iceberg_fqn(database, namespace, table)} ({cols}) partition by ({part})"
