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
    caller        varchar       not null                -- backfill, daily, live, adhoc
);

create table if not exists ops.pipeline_run_log (       -- OP-13
    run_id        varchar       not null,
    dag_id        varchar       not null,
    started_at_utc timestamp_ntz not null,
    ended_at_utc   timestamp_ntz,
    rows_written  variant,                              -- {table: rows}
    status        varchar       not null
);
