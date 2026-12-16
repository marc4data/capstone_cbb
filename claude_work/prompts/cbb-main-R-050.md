# cbb-main-R-050 — Why the first 4 AM run failed, recover it, and make a failed run impossible to miss

**Session:** `main` · **Requests:** R-050, R-047 · **Requirements:** OP-10, OP-12, OP-13, OP-22, FR-50, AG-03
**Estimated run time:** 15–35 minutes (diagnosis and a small build, by the measured history).
**CBBD API calls: zero** for the recovery, which reuses the landed files. A test of the new failure path may cost one daily
run's 13 calls; say so if it does.

Read `CLAUDE.md` first.

## What Cowork found (2026-12-15, from a copy of `.astro/standalone/airflow.db` and the task logs)

Run `scheduled__2026-12-15T12:00:00+00:00`, the first unattended run at the new 4 AM time:
- It started at **12:11 UTC**, 11 minutes late.
- `plan`, all 10 extracts and `verify` succeeded. `extract_plays_date` needed a second try: try 1 started 12:11, try 2 at
  12:31.
- **`publish.wap_stage` failed on all 3 tries**, ending 13:48 UTC (948 s for the last). Everything after it is
  `upstream_failed`: audit, publish, the dbt group and `record_run`.
- **None of the failed tries logged an error.** Each log stops right after "Found credentials in environment variables",
  around 650 bytes. That looks like a process that was suspended or killed, not code that raised.
- The run before it, `scheduled__2026-12-14T12:00`, was started at 22:53 UTC while Marc was at the machine. It succeeded.
- Nothing alerted, and the app's Pipeline page cannot show the failure: `pipeline_run_log` only gets a row on success.

Cowork's hypothesis, **not proven**: the Mac was asleep, or in Power Nap / dark wake, between about 4 and 6 AM Pacific.
That would freeze tasks mid-network call, with no Python exception. Prove or disprove it before fixing anything.

## Tasks

1. **Diagnose.**
   - On the Mac, read the power log for 2026-12-15 between 11:50 and 14:00 UTC (3:50 to 6:00 AM Pacific):
     `pmset -g log`, filtered to Sleep, Wake, DarkWake and Maintenance. No sudo is needed to read it.
   - Line each event up against the task start and end times above, and say plainly whether sleep explains the failure.
   - If it does not, look further: the scheduler and triggerer logs in `.astro/standalone/`, the system log for the Airflow
     processes, and the S3/Glue timeouts from R-023. Report the cause, or the best-supported candidate with its evidence.

2. **Recover today's data with no API calls.** Clear the failed run from `publish.wap_stage` downstream with the Airflow
   CLI against the running instance, so it restages from the files already landed in `data/landing/`. Show the run
   green, its `ops.pipeline_run_log` row and the Snowflake counts for 12-12 to 12-15. If the landed files are not enough
   to restage, stop and say why rather than calling the API.

3. **A failed run is recorded (OP-13, R-047).**
   - Add an `on_failure_callback` on `cbb_daily`, and the same pattern on `cbb_weekly_agent`. It writes a row to the run
     log with a status: add `status` (`success` or `failed`) and `failed_task` columns through `setup_snowflake.py`, so
     existing rows read `success`.
   - The callback must not hide the failure. If its own write fails, the run still fails.
   - The app's Pipeline page shows failed runs in red, with the failed task and a link-style hint to the Airflow log path.
   - Test the callback with a staged failure, and name the red test.

4. **Alert (OP-12).** If `ALERT_WEBHOOK_URL` is set in `.env`, the failure callback posts a short Slack-compatible message:
   the DAG, the run, the failed task, the log path. If it is not set, log that alerting is off, once, and don't fail.
   Test with a local fake endpoint.

5. **The fix for the cause.** Depends on task 1:
   - **If sleep is the cause:** don't change Marc's machine settings, because that is his call. Write in the report and the
     README the options, with the exact commands or settings for each:
     - **(a)** keep the Mac from sleeping on power: System Settings → Battery → Options;
     - **(b)** schedule a wake before the run: `sudo pmset repeat wake MTWRFSU 03:50:00`, plus a `caffeinate` assertion
       held by Airflow while a run is active, so the Mac stays awake until it finishes;
     - **(c)** move the run to a time the Mac is reliably awake.

     Recommend one. Make the code half of (b), the `caffeinate` assertion while a `cbb_daily` run is active, ready but
     off behind a config switch.
   - **If it is something else:** fix it, and watch the fix hold.

6. **Green.** Run `pytest -q`, and the DAG integrity test with the callbacks.

## Out of scope

The live poller, news, REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-050-report.md` with:
- the power-log lines against the task times;
- the cause;
- the recovered run;
- the new columns;
- a failed run as the app shows it (a screenshot under `docs/screens/`);
- the alert test;
- the options and your recommendation;
- the red test names;
- API calls used;
- findings.

The last line is the measured clock line. Commit with the ids, including anything Cowork staged.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-050
# R-050 — 4 AM run failure diagnosed and recovered; failed runs recorded, shown in the app and alerted
```
