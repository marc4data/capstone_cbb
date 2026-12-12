-- OP-27: observability queries for the cbb_daily DAG (and any DAG that tags its Snowflake sessions, OP-20).
-- Adapted from ../w3d1_airflow/homework/query dag run metadata.sql. Replace the database and ops schema if yours differ.
--
-- Limits: INFORMATION_SCHEMA.QUERY_HISTORY covers the last 7 days and returns at most 10,000 queries. Leave out the
-- END_TIME_RANGE_START argument (it filtered everything out in the course lab) and filter with WHERE start_time > ...
-- Credits are not visible to ALL_USERS_ROLE (SNOWFLAKE.ACCOUNT_USAGE is "not authorized"): time, rows and status only.
-- Only Snowflake queries carry the tag: API calls and Iceberg writes are in the ops tables (query 3).

-- 1. Per run and task: queries, failures, seconds
SELECT TRY_PARSE_JSON(query_tag):ds::string   AS ds,
       TRY_PARSE_JSON(query_tag):task::string AS task,
       COUNT(*)                                AS queries,
       COUNT_IF(execution_status <> 'SUCCESS') AS failed,
       ROUND(SUM(total_elapsed_time)/1000, 1)  AS secs
FROM TABLE(BOOTCAMP.INFORMATION_SCHEMA.QUERY_HISTORY(RESULT_LIMIT => 10000))
WHERE TRY_PARSE_JSON(query_tag):dag::string = 'cbb_daily'
  AND start_time > DATEADD('day', -7, CURRENT_TIMESTAMP())
GROUP BY 1, 2
ORDER BY 1 DESC, 2;

-- 2. Every query one task ran
SELECT start_time, query_type, execution_status,
       total_elapsed_time/1000 AS secs, rows_produced, rows_inserted,
       warehouse_name, query_id, LEFT(query_text, 200) AS sql
FROM TABLE(BOOTCAMP.INFORMATION_SCHEMA.QUERY_HISTORY(RESULT_LIMIT => 10000))
WHERE TRY_PARSE_JSON(query_tag):dag::string  = 'cbb_daily'
  AND TRY_PARSE_JSON(query_tag):task::string = 'record_run'
  AND TRY_PARSE_JSON(query_tag):ds::string   = '2026-12-10'
  AND start_time > DATEADD('day', -7, CURRENT_TIMESTAMP())
ORDER BY start_time;

-- 3. One run across all three sources (OP-26): the run log row, the CBBD calls it made, and the Snowflake queries it ran.
--    The run is identified by dag + ds + run, the same fields the tag carries.
WITH calls AS (
    SELECT TRY_PARSE_JSON(tag):dag::string AS dag, TRY_PARSE_JSON(tag):ds::string AS ds, TRY_PARSE_JSON(tag):run::string AS run,
           COUNT(*) AS api_calls, COUNT_IF(status <> 200) AS api_errors, ROUND(SUM(latency_ms)/1000, 1) AS api_secs
    FROM BOOTCAMP.STUDENT_MALEX_CBB_OPS.api_call_log GROUP BY 1, 2, 3),
queries AS (
    SELECT TRY_PARSE_JSON(query_tag):dag::string AS dag, TRY_PARSE_JSON(query_tag):ds::string AS ds, TRY_PARSE_JSON(query_tag):run::string AS run,
           COUNT(*) AS sf_queries, COUNT_IF(execution_status <> 'SUCCESS') AS sf_failed
    FROM TABLE(BOOTCAMP.INFORMATION_SCHEMA.QUERY_HISTORY(RESULT_LIMIT => 10000))
    WHERE start_time > DATEADD('day', -7, CURRENT_TIMESTAMP()) GROUP BY 1, 2, 3)
SELECT r.dag_id, r.ds, r.airflow_run_id, r.summary:verification:failed::int AS audit_failures,
       c.api_calls, c.api_errors, c.api_secs, q.sf_queries, q.sf_failed
FROM BOOTCAMP.STUDENT_MALEX_CBB_OPS.pipeline_run_log r
LEFT JOIN calls   c ON c.dag = r.dag_id AND c.ds = r.ds AND c.run = REGEXP_REPLACE(r.airflow_run_id, '[^A-Za-z0-9_.:@ -]', '_')
LEFT JOIN queries q ON q.dag = r.dag_id AND q.ds = r.ds AND q.run = REGEXP_REPLACE(r.airflow_run_id, '[^A-Za-z0-9_.:@ -]', '_')
ORDER BY r.ds DESC;
