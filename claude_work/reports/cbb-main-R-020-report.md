# cbb-main-R-020 report: daily ingest green in Airflow and unpaused; lines back, season data current, network timeouts bounded

Requests: R-020, R-023, R-025, R-026. Requirements: FR-01, FR-05, FR-06, OP-10, OP-11, OP-22, OP-23, OP-26.
Outcome: **`cbb_daily` ran green in the running Astro instance and is left unpaused.** One task failed first (stale environment in the instance); the cause, the pause, the restart and the second attempt are described under Task 8.

## Task 1: baseline

- `git log -1 --format=%h` at the start: `6998987`. `git status --short`: the register, this prompt, `docs/pipeline_map.html`, `notebooks/explore_raw.ipynb` and `sql/explore_raw.sql` (all staged by Cowork).
- `pytest -q` at the start: **91 passed** (this run). At the end: **98 passed**.
- Snowflake `ops.api_call_log`, rows with `called_at_utc >= 2026-12-01`: **50** (latest 2026-12-14 00:18 UTC, the R-006 era runs).

## Task 2 (R-025): betting lines back

- `lines` added to `include/cbb/iceberg/datasets.py`: typed `season`, `game_date` (UTC date of `startDate`, same rule as games), `game_id` (from `gameId`); partition `season`, `game_date`; key `game_id`; the per-sportsbook `lines` list stays in `record_json`. Added to the loader's windowed datasets and to the daily windowed datasets in `config.yaml`.
- `raw_lines` was created through `python scripts/setup_snowflake.py`, then loaded from `explore/raw/lines` with `python scripts/load_raw.py --datasets lines` (no API calls): units `season2026` (6,380 source, 6,318 loaded, 62 collapsed) and `season2027` (6,091 source, 6,073 loaded, 18 collapsed).
- Evidence: PyIceberg `main` **12,391** rows = Snowflake `count(*)` **12,391** (`count(distinct "game_id")` also 12,391, `game_date` 2025-11-03 to 2027-03-08) = 12,471 source rows − 80 collapsed repeats. Partition spec `season: identity(1), game_date: identity(2)`; no audit branches left.
- README: the "lines out of scope" note is reversed: raw line data is in scope, betting models are not.

## Task 3 (R-026): season-level data stays current

`stats_player_season` (`stats/player/season`), `ratings_adjusted` (`ratings/adjusted`) and `teams` (`teams`) are daily `season_wide` datasets. Each run replaces the current season's partition, like rankings. The audit passes (they have no game days). Calls added: 3 per run; measured total below.

## Task 4 (R-023): network reads are bounded, from `config.yaml` `timeouts:`

| Path | Option (library, version) | Value | Was |
|---|---|---|---|
| S3 reads and writes (PyIceberg/pyarrow) | `s3.connect-timeout`, `s3.request-timeout` (pyiceberg 0.12.0) | 10 s, 60 s | pyarrow's own defaults |
| Glue catalog calls | botocore `Config(connect_timeout, read_timeout)` through a default client config on the botocore session passed as `botocore_session` (boto3/botocore 1.44.23) | 10 s, 60 s | botocore defaults (60 s) |
| Snowflake login and network | `login_timeout`, `network_timeout` (snowflake-connector-python 4.8.1) | 30 s, 60 s | already set |
| Snowflake statement | session parameter `STATEMENT_TIMEOUT_IN_SECONDS` | 1,200 s | **172,800 s (two days)**, the account default |
| CBBD API | `api.timeout_s` | 30 s | already set |

Measured:
- **Snowflake statement, live (the path that really had no practical limit):** with the limit set to 3 s, `call system$wait(20)` was **cancelled after 4.2 s**: `ProgrammingError 000630 (57014): Statement reached its statement or warehouse timeout of 3 second(s)`. The configured value (1,200 s) shows as the session parameter: `show parameters like 'STATEMENT_TIMEOUT_IN_SECONDS'` returned 1200.
- **S3 against an endpoint that accepts connections and never answers** (local black-hole socket, `PyArrowFileIO(...).new_input("s3://bucket/key").exists()`): fails after **11.4 s** with no timeout properties and **7.7 s** with connect 1 s / request 2 s (`OSError ... AWS Error NETWORK_CONNECTION`). pyarrow already bounds a hung S3 call; the properties shorten it. So the earlier stalls were not S3.
- A timeout is an ordinary exception, so it is retryable: Airflow retries any task exception (`retries=2`, exponential back-off), and `wap.read_with_retry` retries `OSError` (what pyarrow raises) on the audit and completed-dates reads. The loader's checkpoint is unchanged: a failed unit records nothing.

Red tests (each break restored; `tests/test_timeouts.py`):
- statement timeout removed from the Snowflake connect → `test_snowflake_connection_sets_login_network_and_statement_timeouts`
- network timeout hard-coded → the same test
- S3 request timeout hard-coded → `test_catalog_s3_reads_and_writes_are_bounded`
- botocore default client config removed → `test_catalog_glue_calls_are_bounded`
- `make_catalog` not passing the botocore session → `test_catalog_glue_calls_are_bounded`

## Task 5 (OP-23): DAG integrity test

`tests/test_dag_integrity.py` runs `tests/dag_probe.py` with the Airflow interpreter (`.venv`) over `dags/`: every DAG imports with no errors and has `is_paused_upon_creation=True`, `max_active_runs=1`, `catchup=False` (set), a `dagrun_timeout`, `retries=2`, `retry_exponential_backoff=True`, `max_retry_delay`, `execution_timeout`, `doc_md`, a UTC `start_date`. The test is skipped where `.venv` is absent.

Staged breaks, each restored: `retries 2 -> 1`, `max_active_runs 1 -> 2`, `catchup False -> True`, and dropping `doc_md` all went **RED** in `tests/test_dag_integrity.py::test_every_dag_carries_the_reference_defaults`.

## Task 6: `airflow dags test cbb_daily 2026-12-13` (throwaway `AIRFLOW_HOME=/tmp/cbb_af`)

Run id `manual__2026-12-14T07:19:58.989048+00:00`, state **success**, 3 min 14 s. The 3-day look-back covered 12-10 to 12-13. Rows per `game_date`, PyIceberg `main` and Snowflake identical in every cell, before → after:

| table | 12-10 | 12-11 | 12-12 | 12-13 |
|---|---|---|---|---|
| games, games_media, lines | 45 → 45 | 19 → 19 | 92 → 92 | 59 → 59 |
| games_teams, games_players | 88 → 88 | 38 → 38 | 30 → **184** | 0 → **118** |
| plays_date | 21,201 → 21,201 | 8,983 → 8,983 | 7,212 → **43,054** | 0 → **28,397** |

Season-wide (rows per season, PyIceberg = Snowflake): rankings 2026 1,575 and 2027 483 (unchanged); teams 365/365 (unchanged); ratings_adjusted 365/365 (unchanged rows, all 365 records updated); stats_player_season 2026 10,023 (unchanged), 2027 9,561 → **9,722**.

The audit passed for every table and no audit branches were left (checked on all 13 tables). The loader-style collapsed/outside counts per table appear on each `wap.stage` summary; the daily DAG's run record carries the stage summaries. `main` moved on the 10 tables the DAG writes and not on conferences, conferences_history or plays_types.

**Changes against the bulk load (12-10 to 12-12), by natural key and md5 of `record_json`, then field by field against the pulled source files:**

- **Nothing changed on 12-10 or 12-11.** Every changed record is on 12-12 or 12-13, the dates whose games were unplayed or in progress when the files were pulled (the pull started 2026-12-12 06:22 UTC).
- games: 141 changed (82 on 12-12, 59 on 12-13). 136 went `scheduled` → `final` (`status`, `homePoints`, `awayPoints`, `homeWinner`, Elo ends, period points); `attendance` filled in for all 141. Example game 375823: `scheduled` → `final`, 92–77.
- lines: 136 changed (scores) and 117 with moved lines (game 375823 Bovada spread −23.5 → −24.5); `startDate` moved on 3 games (e.g. game 378227, 20:00Z → 20:25Z).
- games_media: 4 (3 start-time moves, 1 broadcast change). games_teams: 4 (box-score stats updated, e.g. (375789, 258)). games_players: 14 (players list updated). plays_date: 15 plays corrected on 12-12 (`homeScore` 10, `homeWinProbability` 10, `playText` 6, e.g. play 53976299 "Dusty Stromer Steal." → "Davion Hill Steal.", participants changed too).
- stats_player_season: 2,859 changed and 161 new (2027 only); ratings_adjusted: all 365 (2027) changed: expected, they move with every game.

These are updates the API made since the pull (game results, stat corrections, a play-by-play correction), not a bug.

Run log: **one** `ops.pipeline_run_log` row for the run (`cbb_daily`, ds 2026-12-13, `airflow_run_id` `manual__2026-12-14T07:19:58...`, `verification.failed` 0, shared pool remaining 69,021 of 75,000). `ops.api_call_log` rows for the run carry dag/task/ds/run (`cbb_daily` / `extract.extract_*` / `2026-12-13` / the run id): games, games/media, games/players, games/teams, lines, rankings, ratings/adjusted, stats/player/season, teams 1 call each, plays/date 4 calls, all status 200: **13 calls**.

**Measured calls per daily run: 13** (4 plays/date for the 4-date window + 9 other endpoints, each one call because nothing reached a row cap).

## Task 7: same date again (OP-11, OP-22)

Run `manual__2026-12-14T07:24:26.819664+00:00`, state success. For all 13 tables: zero new keys, zero changed records, and the per-date / per-season counts identical in both engines (games 215, plays_date 101,635, games_teams 428, stats_player_season 19,745, and so on, equal to the first run). Still **one** run-log row for ds 2026-12-13 (now carrying the second run's id). No branches left. The second run cost another 13 calls.

## Task 8: the running instance and unpausing

- **It is this project's instance.** The scheduler is `capstone_cbb/.venv/bin/airflow` (the w3d1 instance on :8080 is a separate process tree and was not touched). Its metadata DB is `capstone_cbb/.astro/standalone/airflow.db`. `airflow dags list` against that DB shows `cbb_daily` with `fileloc = capstone_cbb/dags/cbb_daily.py` (bundle `dags-folder`), `airflow dags list-import-errors` reports none, and the stored DAG held all 16 tasks, including `extract_lines`, `extract_teams`, `extract_stats_player_season`.
- **Unpause.** `airflow dags unpause cbb_daily` at 07:28:32 UTC. Airflow started a run on its own two seconds later (`scheduled__2026-12-14T00:00:00+00:00`, logical date 2026-12-14 00:00 UTC), so no manual trigger was needed.
- **First attempt failed.** Task `plan` failed with `RuntimeError: Set SNOWFLAKE_SCHEMA_OPS in .env (see .env.example).` The instance had been started before `SNOWFLAKE_SCHEMA_OPS`, `SNOWFLAKE_SCHEMA_RAW` and `GLUE_TABLE_PREFIX` were added to `.env`, and `.env` is read when Airflow starts. Per the round rule I paused `cbb_daily` again, then fixed the cause: `astro dev stop` fails for standalone mode here (`Error: failed to execute cmd: exit status 1`), so I stopped this project's own processes by pid (the parent and four children, all `capstone_cbb/.venv/bin/airflow`), removed the stale `.astro/standalone/airflow.pid`, and ran the documented start command (`astro dev start --standalone --port 8081 --no-proxy --no-browser`). The new scheduler has `SNOWFLAKE_SCHEMA_OPS`, `SNOWFLAKE_SCHEMA_RAW`, `GLUE_TABLE_PREFIX` and `AWS_ACCESS_KEY_ID` set. I unpaused again at 07:33:45 UTC; the open run resumed.
- **Result.** Run `scheduled__2026-12-14T00:00:00+00:00`: state **success**, 07:28:34 to 07:36:52 UTC, **16/16 tasks success** (only `plan` needed a second try).
- **Evidence from that run.**
  - `ops.pipeline_run_log`: one row, `cbb_daily`, ds `2026-12-14`, `airflow_run_id scheduled__2026-12-14T00:00:00+00:00`, `verification.failed` 0, planned dates 2026-12-11 to 2026-12-14.
  - `ops.api_call_log` (dag/task/ds/run all set): the same 10 endpoints, 13 calls, all 200.
  - Snowflake per `game_date` for its dates: games 12-11 19, 12-12 92, 12-13 59, 12-14 5; games_teams 38 / 184 / 118 / 4; plays_date 8,983 / 43,054 / 28,397 / 869; seasons: rankings 1,575 / 483, teams 365 / 365, stats_player_season 10,023 / 9,722, ratings_adjusted 365 / 365.
  - Task logs on disk: `.astro/standalone/logs/dag_id=cbb_daily/run_id=scheduled__2026-12-14T00:00:00+00:00/task_id=<task>/attempt=<n>.log` (`plan` has `attempt=1.log`, the failure, and `attempt=2.log`).
- **State left behind.** `cbb_daily` is **unpaused** (`is_paused = 0`). Next scheduled run: **2026-12-15 00:00 UTC = 2026-12-14 4:00 PM PST**. Month-to-date `ops.api_call_log` rows: 89 (50 at the start + 3 runs of 13).

## Findings

1. **The instance's environment is fixed at start.** A task needing a new `.env` variable fails until the instance is restarted. README troubleshooting now says how, including that `astro dev stop` fails in standalone mode here and how to stop the processes by hand.
2. **A scheduled run's `ds` is the run day.** With Airflow 3's cron-trigger timetable the 00:00 UTC run has logical date = that same day (2026-12-14), not the day before. The window is `ds − 3 days … ds`, so the previous game day is covered by the look-back, and `ds` itself is nearly empty at 00:00 UTC (869 plays on 12-14 at 07:30 UTC). The run-log row is keyed by `ds`, so the 12-14 row describes the load that ran on 12-14 and covers 12-11 to 12-14.
3. **Future-dated scheduled games are in the raw tables** (games and lines hold rows to 2027-03-08) because the bulk load took the season's full schedule. A daily run replaces only its own window, so those schedule rows are refreshed only when their dates come into a window.
4. **The earlier loader stall was not S3.** pyarrow already bounds a dead S3 endpoint (11.4 s); the real unbounded wait was a Snowflake statement (two-day default), now 1,200 s.
5. **`stats_player_season` and `ratings_adjusted` rewrite thousands of records every day** (2,859 and 365 changed in one run); raw keeps only the latest copy per key, not history. A historical series of season averages would need snapshots (dbt, R-007).
6. **The instance runs only while the machine is on.** With `catchup=False`, days the machine slept are not backfilled by the scheduler; the 3-day look-back covers up to three missed days.

## Not verified, and why

- The behaviour of Airflow's retry on a real timeout was not triggered: the timeout settings are proven by unit tests, the live Snowflake statement cancel, and the black-hole S3 measurement, not by a timed-out DAG run.
- The Glue read timeout is verified by inspecting the built client's config (`connect_timeout` 4, `read_timeout` 9 in the test), not by a hung Glue endpoint.
- `dbt build`: the `dbt/` folder still has no models.
- Only one scheduled run in the instance was observed; a second, unattended run (2026-12-15 00:00 UTC) has not happened yet.

## API calls this round

13 (`dags test` 12-13) + 13 (rerun) + 13 (the scheduled run) = **39 calls**, all from `ops.api_call_log` (89 rows month-to-date now versus 50 at the start). The lines backfill made none.

## Clock

**Start 2026-12-13 11:14 PM / End 11:37 PM : 22:42**
