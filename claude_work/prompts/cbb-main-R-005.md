# cbb-main-R-005 — Prove the Iceberg landing end to end and have Snowflake read it

**Session:** `main` (primary checkout) · **Requirements:** FR-01, FR-03, FR-06, FR-40, OP-01, OP-20 to OP-27, D1
**Estimated run time:** 60–120 minutes. About 12 CBBD API calls (one daily run plus one `/info`).
Not a long live job: no step should leave anything running after the round ends.

Read `CLAUDE.md` and `REQUIREMENTS.md` first. Follow the Definition of done.

## Why this round

Commit 40ca791 says the raw datasets land in Glue Iceberg through write-audit-publish and that the run
log and call log moved to Snowflake. It has no report, and its own message says Snowflake visibility of
the `malex_cbb` namespace is unverified. Nothing downstream (backfill into Iceberg, dbt) should be built
on it until this round shows it working with real output.

## Tasks

1. **Baseline.** Record `git log -1 --format=%h`, `git status --short`, and `pytest -q` (from
   `.venv-dev`). Report the pass count you see. Do not reuse the 54 from the milestone 1 report.

2. **Read what 40ca791 built** (`include/cbb/iceberg/wap.py`, `include/cbb/daily/publish.py`,
   `include/cbb/snowflake_conn.py`, `include/cbb/runtime.py`, `scripts/setup_glue.py`,
   `scripts/setup_snowflake.py`, `sql/observability.sql`). In the report, state in a few lines what
   the WAP flow actually does: branch name, audits, how publish happens, what a failed audit leaves
   behind. Note any place where it differs from FR-06 or §8.1. Report a difference as a finding; do
   not change REQUIREMENTS.md.

3. **One real daily run with the Snowflake backend.** Run `cbb_daily` for `2026-12-10` with
   `airflow dags test` in a throwaway Airflow home (the README's command; never the running
   instance's metadata DB). Then show, with the query and its output:
   - the Iceberg tables in Glue namespace `malex_cbb`: for each one, the rows on `main`, the current
     snapshot id, and the partition spec (FR-03);
   - the `ops.pipeline_run_log` row for the run (exactly one; rerun the same date and show it is
     still one, per OP-22);
   - the `ops.api_call_log` rows for the run, with their `dag/task/ds/run` fields;
   - the per-task `QUERY_HISTORY` summary and the cross-source join from `sql/observability.sql` for
     this run (OP-26, OP-27).

4. **Watch the WAP audit fail.** Stage a bad batch that the audit must reject (for example a
   duplicate natural key within one dataset), run the publish step, and show: the audit or test that
   went red, by name; the `main` snapshot id before and after (unchanged); what is left on the audit
   branch. Restore and show `main` publishes cleanly again. If the staged break comes back green,
   stop and report that as the finding.

5. **Snowflake reads the Iceberg tables (D1).** Find out whether Snowflake can query the
   `malex_cbb` tables through the database linked to `GLUE_ICEBERG_INT` (the class used `DAY1_GLUE`).
   - If it can: show `select count(*)` for each raw table from Snowflake next to the PyIceberg count
     from task 3. Any mismatch is a finding, with both numbers and both commands.
   - If it cannot: stop this task, quote the exact error, name the tool that produced it, list what
     you tried and what you did not try. Do not create or alter catalog integrations, linked databases
     or grants; those need an admin. State the smallest thing an instructor would have to grant or
     run, as a request Marc can forward.

6. **Count the plays already on disk (FR-40), with no API calls.** From the files in `explore/raw`,
   count `plays_date` rows per season and distinct play ids per season, after removing the
   repeated-plays case found in milestone 1 (unknown-tipoff games appearing on two dates). Say exactly
   which files and which id field you counted. This decides whether more historical seasons are
   needed at all.

7. **Config.** `GET /info` reports the monthly limit as 75,000. Make one `/info` call through
   `CbbdClient`, report limit, used and remaining, then set `monthly_limit` in
   `include/cbb/config.yaml` to the limit it reports. Leave `backfill_ceiling` and `pool_reserve`
   unchanged. Run the budget tests.

## Out of scope

Loading `explore/raw` into Iceberg (that is R-006), dbt, the live poller, the agent. Do not unpause
any DAG in the running Astro instance.

## Report

Write `claude_work/reports/cbb-main-R-005-report.md` with: what was proven (each with its command
and actual output or row counts), the red test from task 4 by name, findings, anything not verified
and why, and API calls used this round (from `ops.api_call_log`, not estimated). Commit with ids in
the message.

End the reply with the report link, the handoff cell below and the measured clock line.

```
project-round-close cbb-main-R-005
# R-005 — Iceberg landing proven end to end; Snowflake read of malex_cbb
```
