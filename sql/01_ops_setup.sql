-- One-time Snowflake setup: the ops schema. Run it in the capstone database, as your role.
-- Not yet executed: the first round that has Snowflake access runs it and records the output.
create schema if not exists ops;

create table if not exists ops.api_call_log (          -- OP-01
    called_at_utc timestamp_ntz not null,
    endpoint      varchar       not null,
    params        varchar,
    status        number,                               -- null when no response arrived
    latency_ms    number,
    run_id        varchar       not null,
    caller        varchar       not null,               -- backfill, daily, live, adhoc
    tag           varchar                               -- JSON {dag, task, ds, run}, same as the QUERY_TAG (OP-26)
);

create table if not exists ops.pipeline_run_log (       -- OP-13
    run_id        varchar       not null,
    dag_id        varchar       not null,
    started_at_utc timestamp_ntz not null,
    ended_at_utc   timestamp_ntz,
    rows_written  variant,                              -- {table: rows}
    status        varchar       not null
);

-- OP-22: one row per dag_id + interval_start_utc, replaced (delete then insert, one transaction) on every rerun.
create table if not exists ops.pipeline_run_log_v2 (
    dag_id             varchar       not null,
    ds                 varchar       not null,
    interval_start_utc timestamp_ntz not null,
    airflow_run_id     varchar       not null,
    summary            variant       not null,
    recorded_at_utc    timestamp_ntz not null
);
