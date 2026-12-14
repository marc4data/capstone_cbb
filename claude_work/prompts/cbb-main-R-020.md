# cbb-main-R-020 — Daily ingest end to end in Airflow: lines back, season data current, timeouts, proven, unpaused

**Session:** `main` · **Requests:** R-020, R-023, R-025, R-026 · **Requirements:** FR-01, FR-05, FR-06, OP-10, OP-11,
OP-22, OP-23, OP-26
**Estimated run time:** 75–150 minutes. **CBBD API calls: about 40–60.** That covers two `airflow dags test` runs and
one run in the live instance, about 14 each, plus 0 for the lines backfill, which loads from disk.
**Marc approved unpausing `cbb_daily` on 2026-12-13**, once tasks 2 to 7 are green. Task 8 waits for one Airflow run in
the running instance. If that run is still going when a reply is due, follow the long-live-job rule in CLAUDE.md.

Read `CLAUDE.md` first (clock format: `H:MM:SS` from an hour on). Then read the R-006 report and register rows R-016,
R-020 and R-023 to R-026.

## Why this round

The milestone is daily ingest running unattended in Airflow. Four pieces are missing:
- **R-020:** the DAG has not run since its code changed in 0602672.
- **R-025:** Marc wants betting lines back. Spreads and totals feed "best upcoming games" and the slate, and upsets feed
  standouts.
- **R-026:** player season stats, adjusted ratings and teams were loaded once and are not refreshed. The agent's
  standout rule needs current season averages.
- **R-023:** network reads can hang with no timeout, which breaks an unattended scheduler.

## Tasks

1. **Baseline.**
   - `git log -1 --format=%h`, `git status --short`, and the `pytest -q` count from this run (91 after R-006).
   - Month-to-date rows in `ops.api_call_log`.

2. **R-025: betting lines back.**
   - Add `lines` to `include/cbb/iceberg/datasets.py`:
     - typed columns `season`, `game_date` (UTC date of `startDate`, same rule as games) and `game_id`;
     - partition `season`, `game_date`; key `game_id`;
     - the nested `lines` list (one entry per sportsbook) stays in `record_json`.
   - Create `raw_lines` **through `scripts/setup_snowflake.py`**.
   - Load seasons 2026 and 2027 from `explore/raw/lines` with `scripts/load_raw.py`. No API calls.
   - Add `lines` back to the daily windowed datasets in `config.yaml`.
   - Show PyIceberg = Snowflake for `raw_lines`, and the source rows next to the loaded rows.
   - Mark the README's "out of scope" note on lines as reversed: raw line data is in scope, betting models are not.

3. **R-026: season-level data stays current.**
   - Add `stats_player_season`, `ratings_adjusted` and `teams` to the daily `season_wide` datasets. Each run replaces
     the current season's partition, like rankings.
   - The audit must still pass: these datasets have no game days.
   - Record the call cost per run, measured in task 6.

4. **R-023: timeouts on every network read.**
   - Find each path that can block without a limit: S3 reads and writes through PyIceberg/pyarrow, Glue catalog calls,
     Snowflake connections and queries. The CBBD client already has `timeout_s`.
   - Bound each one from `config.yaml`, using options the installed library versions actually support. Name the option
     and version in the report.
   - Prove at least one bounded path with a staged break: an endpoint that never answers fails within the timeout
     instead of hanging. Name the red test.
   - The loader's checkpoint and the DAG's retries must still treat a timeout as retryable.

5. **OP-23: DAG integrity test.** Load every DAG in `dags/` with no import errors and assert the reference defaults on
   each:
   - `is_paused_upon_creation=True`, `max_active_runs=1`, `catchup` set, a `dagrun_timeout`;
   - `default_args`: `retries=2`, `retry_exponential_backoff=True`, `max_retry_delay`, `execution_timeout`;
   - `doc_md` present, a UTC `start_date`.

   Break one setting and name the red test.

6. **`cbb_daily` for 2026-12-13 with `airflow dags test`**, in a throwaway Airflow home, never the running instance's
   metadata DB.
   - With the 3-day look-back the run covers 12-10 to 12-13. It replaces three dates from the bulk load and adds the
     first new one.
   - For every table the DAG writes, show side by side, in PyIceberg `main` and in Snowflake:
     - rows per `game_date` for 12-10 to 12-13, before and after (per season for season-wide tables);
     - collapsed repeats and rows outside the window;
     - the audit result, and no branches left.
   - A change on 12-10 to 12-12 against the bulk load is either a stat correction the API made since 2026-12-12 or a
     bug. Show which, with game ids.
   - Show one `ops.pipeline_run_log` row, and the run's `ops.api_call_log` rows with `dag/task/ds/run`.
   - State the measured calls per daily run.

7. **Idempotency (OP-11, OP-22).** Run the same date again. Show identical counts in both engines, still one run-log
   row, and no branches left.

8. **Into the running instance, and unpause.**
   - Show that the Astro standalone instance on :8081 loads this project's DAGs from this folder (the metadata-DB trap
     in CLAUDE.md), with no import errors.
   - Unpause `cbb_daily`. Report whether Airflow starts a run for the latest interval on its own (`catchup=False`). If
     it does not within 5 minutes, trigger one run for the latest interval from the CLI against the running instance.
   - Show that run in the instance with every task green, its `ops.pipeline_run_log` row, its `ops.api_call_log` rows,
     and the Snowflake counts for its dates.
   - Report the next scheduled run time in UTC and Pacific.
   - **Leave `cbb_daily` unpaused.**
   - If any task fails, pause it again, report the failure with the task log path and the error, and stop.

## Out of scope

dbt (R-007), the live poller, the agent, REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-020-report.md` containing:
- each claim with its command and output;
- the red test names from tasks 4 and 5;
- the measured calls per daily run;
- where the Airflow task logs for the instance run are on disk;
- findings, and anything not verified.

The last line is the measured clock line. Commit with the ids, including the staged register, notebook and SQL
worksheet and this prompt if they are still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-020
# R-020 — cbb_daily green in Airflow and unpaused: lines back (R-025), season data current (R-026), timeouts (R-023)
```
