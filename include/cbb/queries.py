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


def publish_columns(db: str, ops: str) -> list[str]:
    """R-057: the columns that approval and cbb_publish add to ops.post_queue, one idempotent alter each (also run once on the live table)."""
    return [f"alter table {db}.{ops}.post_queue add column if not exists {col}" for col in (
        "approved_at_utc timestamp_ntz", "approved_text_sha256 varchar", "publish_status varchar", "platform_post_id varchar",
        "platform_url varchar", "published_at_utc timestamp_ntz", "publish_error varchar", "publish_manifest variant")]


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
            recorded_at_utc    timestamp_ntz not null,
            status             varchar       not null,
            failed_task        varchar,
            error              varchar)""",
        # FR-04: one row per completed backfill unit (a dataset and a season, month or `all`), replaced on a rerun
        f"""create table if not exists {db}.{ops}.iceberg_load_checkpoint (
            dataset         varchar       not null,
            unit            varchar       not null,
            source_rows     number        not null,
            loaded_rows     number        not null,
            snapshot_id     varchar,
            run_id          varchar       not null,
            loaded_at_utc   timestamp_ntz not null)""",
        # AG-05: posts waiting for review. content_hash is one series, platform and ISO week: Snowflake does not enforce
        # unique, so the insert is a MERGE on it (insert_post).
        f"""create table if not exists {db}.{ops}.post_queue (
            post_id           varchar       not null,
            run_id            varchar       not null,
            series            varchar       not null,
            platform          varchar       not null,
            post_text         varchar       not null,
            post_len          number        not null,
            scheduled_for_utc timestamp_ntz not null,
            embargo_until_utc timestamp_ntz,
            review_status     varchar       not null,
            content_hash      varchar       not null unique,
            source_rows       variant       not null,
            images            variant)""",
        # R-044: the post's graphics, [{path, sha256}], for a queue created before the column existed
        f"alter table {db}.{ops}.post_queue add column if not exists images variant",
        # R-057: approval pins the exact text (SHA-256) and its time; the publish columns are what cbb_publish records after each
        # hand-over to social_publisher. `create table if not exists` adds nothing to a live table, so each column is its own alter.
        *publish_columns(db, ops),
        # R-054: one row per game per hourly snapshot on Saturdays, from the CBBD games endpoint (light data: no Iceberg, no dbt)
        f"""create table if not exists {db}.{ops}.saturday_games (
            snapshot_at_utc timestamp_ntz not null,
            run_id          varchar       not null,
            game_date_pt    date          not null,
            game_id         number        not null,
            status          varchar       not null,
            start_utc       timestamp_ntz,
            home_team       varchar,
            away_team       varchar,
            home_points     number,
            away_points     number,
            periods         number)""",
        # AG-06: one row per agent run, skipped ones included
        f"""create table if not exists {db}.{ops}.agent_action_log (
            run_id         varchar       not null,
            run_time_utc   timestamp_ntz not null,
            series         varchar       not null,
            evidence       variant,
            decision       variant,
            action         varchar       not null,
            outcome        varchar       not null,
            model          varchar,
            prompt_version varchar,
            tokens_in      number,
            tokens_out     number)""",
    ]


def insert_saturday_game(db: str, ops: str) -> str:
    cols = ("snapshot_at_utc", "run_id", "game_date_pt", "game_id", "status", "start_utc", "home_team", "away_team",
            "home_points", "away_points", "periods")
    return f"insert into {ident(db)}.{ident(ops)}.saturday_games ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))})"


def delete_saturday_snapshot(db: str, ops: str) -> str:
    """A rerun of the same hour replaces its own snapshot: parameters run_id."""
    return f"delete from {ident(db)}.{ident(ops)}.saturday_games where run_id = %s"


def latest_snapshot(db: str, ops: str) -> str:
    return f"select max(snapshot_at_utc) from {ident(db)}.{ident(ops)}.saturday_games"


def saturday_latest(db: str, ops: str) -> str:
    """The newest snapshot of one Pacific date, each game with its status in the snapshot before (parameters: the date, twice)."""
    t = f"{ident(db)}.{ident(ops)}.saturday_games"
    return f"""with s as (
        select game_id, status, start_utc, home_team, away_team, home_points, away_points, periods, snapshot_at_utc,
               lag(status) over (partition by game_id order by snapshot_at_utc) as prev_status
        from {t} where game_date_pt = %s)
      select s.*, count(*) over () as games_today, sum(iff(status = 'final', 1, 0)) over () as finals_so_far
      from s where snapshot_at_utc = (select max(snapshot_at_utc) from {t} where game_date_pt = %s)"""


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
            "(dag_id, ds, interval_start_utc, airflow_run_id, summary, recorded_at_utc, status, failed_task, error) "
            "select %s, %s, %s, %s, parse_json(%s), %s, %s, %s, %s")

def checkpoint_units(db: str, ops: str) -> str:
    return f"select dataset, unit from {ident(db)}.{ident(ops)}.iceberg_load_checkpoint"


def delete_checkpoint(db: str, ops: str) -> str:
    return f"delete from {ident(db)}.{ident(ops)}.iceberg_load_checkpoint where dataset = %s and unit = %s"


def insert_checkpoint(db: str, ops: str) -> str:
    return (f"insert into {ident(db)}.{ident(ops)}.iceberg_load_checkpoint "
            "(dataset, unit, source_rows, loaded_rows, snapshot_id, run_id, loaded_at_utc) values (%s, %s, %s, %s, %s, %s, %s)")


def latest_daily_run(db: str, ops: str) -> str:
    return (f"select ds, airflow_run_id, recorded_at_utc, summary:dbt:test:quarantine:share_pct::float "
            f"from {ident(db)}.{ident(ops)}.pipeline_run_log where dag_id = 'cbb_daily' and status = 'success' order by recorded_at_utc desc limit 1")


def insert_post(db: str, ops: str) -> str:
    """Insert unless a row that was not rejected has this content_hash: a rerun queues nothing (AG-05), and a rejected post
    frees its slot (R-044). Parameters: the columns, source_rows, images, then content_hash again."""
    cols = ("post_id", "run_id", "series", "platform", "post_text", "post_len", "scheduled_for_utc", "embargo_until_utc",
            "review_status", "content_hash")
    table = f"{ident(db)}.{ident(ops)}.post_queue"
    return (f"insert into {table} ({', '.join(cols)}, source_rows, images) select "
            + ", ".join(["%s"] * len(cols)) + ", parse_json(%s), parse_json(%s) "
            + f"where not exists (select 1 from {table} where content_hash = %s and review_status <> 'rejected')")


def featured_game_ids(db: str, ops: str) -> str:
    return (f"select distinct f.value:game_id::bigint from {ident(db)}.{ident(ops)}.post_queue q, lateral flatten(input => q.source_rows) f "
            "where q.review_status <> 'rejected' and yearofweekiso(q.scheduled_for_utc) = %s and weekiso(q.scheduled_for_utc) = %s "
            "and f.value:game_id::bigint is not null")


def queued_posts(db: str, ops: str) -> str:
    return (f"select post_id, series from {ident(db)}.{ident(ops)}.post_queue "
            "where review_status = 'ready_for_review' and series = %s")


def set_review_status(db: str, ops: str) -> str:
    """Only a post that is ready_for_review can be reviewed: a second review changes nothing (R-011)."""
    return (f"update {ident(db)}.{ident(ops)}.post_queue set review_status = %s "
            "where post_id = %s and review_status = 'ready_for_review'")


def post_for_review(db: str, ops: str) -> str:
    return f"select series, review_status, post_text from {ident(db)}.{ident(ops)}.post_queue where post_id = %s"


def approve_post(db: str, ops: str) -> str:
    """R-057: approving pins the text. The update matches the text that was read, so a change between reading and approving approves nothing."""
    return (f"update {ident(db)}.{ident(ops)}.post_queue set review_status = 'approved', approved_at_utc = %s, approved_text_sha256 = %s "
            "where post_id = %s and review_status = 'ready_for_review' and post_text = %s")


def due_posts(db: str, ops: str) -> str:
    """Approved, text pinned, due, and not yet handed over (or waiting or failed, which are tried again; a dry run again only once live).
    Parameters: live (1 or 0), now (UTC). Oldest due first."""
    due = "(case when scheduled_for_utc > approved_at_utc then scheduled_for_utc else approved_at_utc end)"
    return (f"select post_id, series, post_text, approved_text_sha256, approved_at_utc, images from {ident(db)}.{ident(ops)}.post_queue "
            "where review_status = 'approved' and approved_text_sha256 is not null and approved_at_utc is not null "
            "and (publish_status is null or publish_status in ('waiting', 'failed') or (publish_status = 'dry_run' and %s = 1)) "
            f"and {due} <= %s order by {due}, post_id")


def set_publish_result(db: str, ops: str) -> str:
    return (f"update {ident(db)}.{ident(ops)}.post_queue set publish_status = %s, platform_post_id = %s, platform_url = %s, "
            "published_at_utc = %s, publish_error = %s, publish_manifest = parse_json(%s) where post_id = %s")


def backfill_approvals(db: str, ops: str) -> str:
    """One-off (R-057): posts approved before the columns existed get the hash of their current text and the review time from the action log."""
    q, a = f"{ident(db)}.{ident(ops)}.post_queue", f"{ident(db)}.{ident(ops)}.agent_action_log"
    return (f"update {q} p set approved_at_utc = l.t, approved_text_sha256 = sha2(p.post_text, 256) from "
            f"(select decision:post_id::string as post_id, max(run_time_utc) as t from {a} where action = 'human_review' and outcome = 'approved' "
            "group by 1) l where p.post_id = l.post_id and p.review_status = 'approved' and p.approved_text_sha256 is null")


def insert_action(db: str, ops: str) -> str:
    return (f"insert into {ident(db)}.{ident(ops)}.agent_action_log (run_id, run_time_utc, series, evidence, decision, action, "
            "outcome, model, prompt_version, tokens_in, tokens_out) "
            "select %s, %s, %s, parse_json(%s), parse_json(%s), %s, %s, %s, %s, %s, %s")
