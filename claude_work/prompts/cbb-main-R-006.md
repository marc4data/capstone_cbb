# cbb-main-R-006 — Fix the branch audit and partitions, then load the pulled raw files into Iceberg

**Session:** `main` · **Requests:** R-014, R-015, then R-006 · **Requirements:** FR-01, FR-02, FR-03, FR-04,
FR-06, FR-40, OP-21, OP-26
**Estimated run time:** 45–120 minutes. **CBBD API calls: zero.** Everything loads from files already on disk.
The bulk load (task 4) may run long. If it is still running when a reply is due, follow the long-live-job
rule in CLAUDE.md: one progress line, what is proven so far, and no handoff cell yet.

Read `CLAUDE.md` (including Definition of done item 5, new: the report ends with the clock line) and the
R-005 report (`claude_work/reports/cbb-main-R-005-report.md`) first.

## Scope defaults (Marc may override before or during the round)

- **Endpoints:** CORE + SHOULD from `claude_work/reports/api-exploration-report.md`. CORE: games, games/teams,
  games/players, plays/date, plays/types, rankings, teams, conferences, conferences/history (the scoreboard is
  live data, not part of this load). SHOULD: stats/player/season, ratings/adjusted, games/media. Everything
  else in `explore/raw` stays on disk, unloaded.
- **Seasons:** 2026 (complete) and 2027 (through the latest pulled date). **Do not load season 2025.** Its
  files stop at 2024-12-31 (57 of about 150 days), so it would be a partial season in every downstream stat.
- **Daily DAG:** if betting `lines` is out of the endpoint scope above (it is, by default), remove it from the
  daily datasets in `include/cbb/config.yaml` and from `cbb_daily`. Tests must still pass (R-016).

## Tasks

1. **Baseline.** `git log -1 --format=%h`, `git status --short`, `pytest -q` count from this run. Record the
   CBBD `usedCalls` from `ops.api_call_log` (not `/info`) so task 6 can show zero new calls.

2. **R-014: the branch audit checks the data, not only itself.** Extend `wap.audit` so that, reading the
   staged branch, it fails on: a duplicate natural key within the staged partition; a null natural key;
   zero rows for a dataset that should have rows on that date (games, plays and box scores on a date that
   has scheduled games). Keys come from typed columns (task 3), not from parsing `record_json` at audit
   time. Keep the existing checks. Then stage each break against a scratch table and **name the check that
   goes red for each**: (a) a duplicated play id, (b) a null game id, (c) an empty plays partition on a
   game day. Show `main` unchanged after each. If any break comes back green, stop and report it.

3. **R-015: partitions and typed columns per FR-03 and FR-02.** Add typed columns extracted at landing:
   at least `season` (int), `game_date` (date) and the natural key for each dataset. Partition games, plays
   and box scores by `season` and `game_date`, rankings by `season` and `week`, small reference datasets
   (teams, conferences, play types) unpartitioned or by `season`. **Decide and document** which source
   field `game_date` comes from (the request date the API was called with, or the record's
   `gameStartDate` in UTC) and how that interacts with the repeated plays found in R-003 and R-005 (the
   same play id in two date files). State the decision and the reason in the README "Design decisions"
   section. The seven existing `malex_cbb` tables hold only reproducible test data: drop and recreate them
   with the new spec. Do not touch any table outside `malex_cbb`.

4. **R-006: bulk load.** Write a resumable loader (FR-04) that reads `explore/raw` for the scoped
   endpoints and seasons and lands them through the same write-audit-publish path as the daily DAG, one
   unit per dataset and date (or per season for season-level datasets), with a checkpoint so a rerun loads
   nothing twice. Repeated plays across two date files must not become duplicate keys in one partition.
   Handle them per your task 3 decision, and count how many you collapsed. Every task-style step returns a
   small summary (OP-21) carrying the dag/task/ds/run fields (OP-26).

5. **Evidence (FR-40 and FR-01).** For each loaded table: rows on `main`, the current snapshot id, the
   partition spec, and the row count from the source files for the same scope, side by side. Any
   difference must be explained by the repeated plays from task 4, with the number. For plays: `count(*)`
   and `count(distinct play id)` on `main` via PyIceberg (Snowflake is still blocked). Both must be over
   1,000,000 and equal. Then rerun the loader and show it adds 0 rows.

6. **No API calls.** Show `ops.api_call_log` `usedCalls` unchanged since task 1.

7. **Snowflake diagnostic for the instructor request (D1, optional, about 15 min).** Using PyIceberg, create
   one 1-row table `cbb_visibility_probe` in the class namespace `malex` (the one whose tables already appear
   in `DAY1_GLUE`), wait 10 minutes, and check whether Snowflake lists it under `DAY1_GLUE."malex"`. Report
   the result either way, then drop the probe table. It tells the instructor whether the problem is the
   namespace or PyIceberg-written tables in general. Do not create or alter integrations, linked databases
   or grants.

8. **README.** Add a "Design decisions" entry: publish is per table, so a failure partway through
   `publish_all` leaves some tables published for that date. Reruns are safe (published tables return
   `already`). This is accepted for the capstone (R-005 finding 3).

## Out of scope

dbt, the live poller, new API calls of any kind, changes to REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-006-report.md` with each claim and its command and output, the red
check names from task 2, the task 3 decision, findings and anything not verified. The last line is the
measured clock line. Commit with the request and requirement ids, including the CLAUDE.md edit and this
prompt if they are still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-006
# R-006 — audit checks keys (R-014), FR-03 partitions (R-015), raw files loaded into Iceberg with no API calls
```
