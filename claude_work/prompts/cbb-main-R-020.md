# cbb-main-R-020 — Prove cbb_daily on the new per-dataset tables, add timeouts, make it safe to unpause

**Session:** `main` · **Requests:** R-020, R-023 · **Requirements:** FR-05, FR-06, OP-10, OP-11, OP-22, OP-23, OP-26
**Estimated run time:** 30–75 minutes. **CBBD API calls: about 20** (two `cbb_daily` runs of about 10 each).
Not a long live job. Nothing is left running, and nothing is unpaused.

Read `CLAUDE.md` first, including the clock format: `H:MM:SS` from an hour on. Then read the R-006 report.

## Why this round

0602672 changed `cbb_daily` (per-dataset staging, the data-checking audit, refresh after publish), but the DAG has not
run since. R-006 says this under "not verified". Daily data flow is a capstone requirement, so the DAG must be proven on
the new tables before Marc decides whether to unpause it. R-006 also found that network reads can hang with no timeout
(R-023), which matters once Airflow runs unattended.

## Tasks

1. **Baseline.** Record `git log -1 --format=%h`, `git status --short`, the `pytest -q` count from this run (91 at the
   end of R-006), and the month-to-date rows in `ops.api_call_log`.

2. **R-023: timeouts on every network read.**
   - Find each network path that can block without a limit: S3 reads and writes through PyIceberg/pyarrow, Glue
     catalog calls, Snowflake connections and queries. The CBBD client already has `timeout_s`.
   - Give each one a bounded timeout from `include/cbb/config.yaml`. Use the options the libraries actually support:
     check them in the installed versions, not from memory, and name the option and version in the report.
   - Prove at least one bounded path with a staged break: point it at an endpoint that never answers and show that it
     fails within the timeout instead of hanging. Name the red test.
   - The checkpointed loader and the DAG's retries must still treat a timeout as retryable.

3. **OP-23: DAG integrity test.** No test asserts the DAG settings yet. Add one that loads every DAG in `dags/` with
   no import errors and asserts the reference defaults on each:
   - `is_paused_upon_creation=True`, `max_active_runs=1`, `catchup` set, a `dagrun_timeout`;
   - `default_args` `retries=2`, `retry_exponential_backoff=True`, `max_retry_delay`, `execution_timeout`;
   - `doc_md` present, a UTC `start_date`.

   Break one setting and name the test that goes red.

4. **`cbb_daily` on the new tables: the first date after the bulk load.** Run
   `airflow dags test cbb_daily 2026-12-13` in a throwaway Airflow home (the README command, never the running
   instance's metadata DB). With the 3-day look-back it covers 2026-12-10 to 2026-12-13, so it replaces three dates the
   bulk load wrote and adds the first new one. For every table the DAG writes, show side by side:
   - rows per `game_date` for 12-10 to 12-13 before and after, in PyIceberg `main` and in Snowflake;
   - collapsed repeats and rows outside the window, from the run summary;
   - the audit result (green), and no audit branches left.

   Any change on 12-10 to 12-12 versus the bulk load is either a stat correction the API made since 2026-12-12 or a
   bug. Show which, with game ids. Show one `ops.pipeline_run_log` row, and the run's `ops.api_call_log` rows with
   `dag/task/ds/run`.

5. **Idempotency (OP-11, OP-22).** Run the same date again. Show identical per-date counts in both engines, still one
   run-log row, and no new audit branches.

6. **Ready to unpause, but do not unpause.**
   - Show that the Astro standalone instance on :8081 loads this project's DAGs from this folder (the metadata-DB trap
     in CLAUDE.md), and that `cbb_daily` parses there with no import errors.
   - Show its schedule and the next run it would make.
   - State in one line what one day of the schedule costs in CBBD calls, measured from task 4, not estimated.
   - Leave it paused. Marc decides.

## Out of scope

dbt (R-007), the live poller, the bulk loader beyond the timeout change, REQUIREMENTS.md, and unpausing anything.

## Report

Write `claude_work/reports/cbb-main-R-020-report.md`: each claim with its command and output, the red test names from
tasks 2 and 3, findings, anything not verified, and the API calls used this round from `ops.api_call_log`. The last
line is the measured clock line. Commit with the ids, including the staged register, CLAUDE.md and this prompt if
they are still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-020
# R-020 — cbb_daily proven on the per-dataset tables, timeouts on network reads (R-023), DAG integrity test; still paused
```
