# Milestone 1: daily ingestion in Airflow (status)

Requirements touched: OP-10, OP-20 to OP-26, FR-05, FR-06 (audit), OP-01.

## Proven
- `dags/cbb_daily.py` parses with no import errors: tasks plan, extract (7 datasets), verify, record_run.
- A full `airflow dags test cbb_daily 2026-12-10` (throwaway Airflow home, real CBBD calls) ran every task to success:
  143 games, 284 team and 284 player box-score rows, 143 media and 143 line rows, 89,905 plays over 4 dates, 483 ranking rows.
  10 API calls; every call row in `logs/api_calls.jsonl` carries `{dag, task, ds, run}`. One row in the run log.
- `pytest -q`: 54 passed. Every new guard was watched failing (staged break, named red test, restored).

## Found while building
- Games with an unknown start time (`00:00Z`) come back from `plays/date` for their own date AND the day before, with identical plays
  (23,552 repeated plays in this window). Duplicates within one date file still fail the audit; across files they are reported and
  staging must keep the latest copy per play id.
- games/teams and games/players caps are in rows (3,000 and 1,000), not games; `fetch_capped` splits on rows.

## Not done yet (decisions needed)
- Landing is local files, run log is a local file, call log is a file. Glue now works with the capstone keys; the Iceberg WAP landing
  and the Snowflake `ops` tables need the Snowflake passphrase or PAT in `.env` and the choice of Glue namespace (D1).
- Not yet run under a real scheduler: the Astro standalone instance for this project has not been started. The w3d1 instance is
  running on this machine; the start command is recorded here only after it has run successfully.
- OP-27 `sql/observability.sql`, the DAG integrity test and Airflow in this project's own venv are still to do.
