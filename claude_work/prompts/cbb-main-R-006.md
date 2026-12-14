# cbb-main-R-006 — Per-dataset partitions and a real branch audit, then load the pulled raw files into Iceberg

**Session:** `main` · **Requests, in order:** R-015, R-014, then R-006 (with R-016, R-017, R-018) · **Requirements:**
FR-01, FR-02, FR-03, FR-04, FR-06, FR-40, OP-21, OP-26
**Estimated run time:** 60–150 minutes. **CBBD API calls: zero.** Everything loads from files already on disk.
The bulk load (task 6) may run long. If it is still running when a reply is due, follow the long-live-job rule in
CLAUDE.md: one progress line, what is proven so far, and no handoff cell yet.

Read `CLAUDE.md` first, including Definition of done item 5: the report ends with the clock line. Then read the
R-005 report in full, including its addendum, and the register rows R-005, R-014 to R-018
(`claude_work/cbb_request_register.md`).

## The rule this round must respect (R-005 addendum, commit c1c0107)

**Snowflake creates every raw table; PyIceberg only writes to it.** Tables PyIceberg creates in Glue never
appear in `DAY1_GLUE`. A table created from Snowflake (`create iceberg table` with columns, via
`scripts/setup_snowflake.py` and `include/cbb/iceberg/ddl.py`) is visible to both. Snowflake shows a PyIceberg
publish only after `alter iceberg table … refresh`, which `publish.publish_all(catalog, staged, refresh)` runs.
Setup order: `scripts/setup_glue.py`, then `scripts/setup_snowflake.py`.

## Scope defaults (Marc may override before or during the round)

- **Endpoints:** CORE + SHOULD from `claude_work/reports/api-exploration-report.md`.
  - CORE: games, games/teams, games/players, plays/date, plays/types, rankings, teams, conferences,
    conferences/history. The scoreboard is live data and is not part of this load.
  - SHOULD: stats/player/season, ratings/adjusted, games/media.
  - Everything else in `explore/raw` stays on disk, unloaded.
- **Seasons:** 2026 (complete) and 2027 (through 2026-12-12, the last non-empty pulled date). **Do not load season
  2025.** Its files stop at 2024-12-31 (57 of about 150 days).
- **Betting lines (R-016):** out of scope. Remove `lines` from the daily datasets in `include/cbb/config.yaml` and
  from `cbb_daily`, drop `raw_lines` in Glue, and keep it out of `setup_snowflake.py`. Tests must still pass.

## Tasks

1. **Baseline.** Record `git log -1 --format=%h`, `git status --short`, and the `pytest -q` count from this run (it
   was 72 at the end of R-005). Record the month-to-date CBBD call count from `ops.api_call_log` so task 8 can show
   zero new calls.

2. **R-015 first test, on a throwaway table. Stop if any step fails.** From Snowflake, create a throwaway Iceberg
   table in `malex_cbb` with typed columns including `season` (int) and `game_date` (date), declared with
   `partition by ("season", "game_date")`. Then show:
   - (a) Snowflake accepts the DDL, and PyIceberg sees the table with that partition spec;
   - (b) a PyIceberg branch write that overwrites one `game_date` partition (filter on `game_date`, the way
     `stage` filters on `ds` today), then publish and refresh, replaces only that partition. Show Snowflake
     counts per partition before and after, with a second partition left untouched;
   - (c) a rankings-style spec, `partition by ("season", "week")`, also works.
   Drop the throwaway table(s) afterwards. If (a), (b) or (c) fails, do not continue to task 3: report the exact
   error and the tool that produced it, then stop the round with a finding.

3. **R-015: per-dataset schemas and partitions.**
   - Replace the one shared `wap.SCHEMA` / `wap.PARTITION` with a schema and partition spec per dataset. Each keeps
     the FR-02 columns and `record_json`, and adds typed columns extracted at landing: at least `season`, and for
     game-level datasets `game_date` and the dataset's natural key.
   - Partitions:
     - games, plays and box scores: `season`, `game_date`;
     - rankings: `season`, `week`;
     - season-level datasets (player season stats, adjusted ratings): `season`;
     - reference datasets (teams, conferences, conference history, play types): unpartitioned, or `season` where the
       data has one.
   - `ddl.py` derives each table's Snowflake DDL from its own schema and spec.
   - **Decide and document** which source field `game_date` comes from: the request date the API was called with,
     or the record's `gameStartDate` (and in which time zone). Explain how that choice handles the repeated plays
     (the same play id in two date files, R-003 and R-005). Put the decision and the reason in the README "Design
     decisions" section.
   - Drop the existing `malex_cbb` raw tables in Glue (they hold only the reproducible 2026-12-10 daily run) and
     recreate every in-scope table through `setup_snowflake.py`. Never let PyIceberg create one. Touch nothing
     outside `malex_cbb`.

4. **New guard: staging never creates a table.** In `wap.stage`, replace `create_table_if_not_exists` with a load
   that fails with a clear message ("create it with scripts/setup_snowflake.py"). Make `setup_snowflake.py` create
   every dataset in scope, not only the daily ones. Stage into a missing table, **name the check that goes red**,
   and show no table was created in Glue.

5. **R-014: the branch audit checks the data, not only itself.** Extend `wap.audit` so that, reading the staged
   branch, it fails on:
   - a duplicate natural key within the staged partition;
   - a null natural key;
   - zero rows for games, plays or box scores on a date that has **completed** games. Dates with no completed
     games, such as the zero-row files after 2026-12-12 (R-018), must not go red.

   Keys come from the typed columns of task 3, not from parsing `record_json` at audit time. Keep the existing
   checks. Then stage each break against a scratch table created through Snowflake, and **name the check that
   goes red for each**:
   - (a) a duplicated play id;
   - (b) a null game id;
   - (c) an empty plays partition on a date with completed games.

   Also show (d): a zero-row future date passes. Show `main` unchanged after (a) to (c). If any break comes back
   green, stop and report it.

6. **R-006: bulk load.** Write a resumable loader (FR-04) that reads `explore/raw` for the scoped endpoints and
   seasons.
   - It lands them through `wap.stage`, `audit` and `publish_all` with a Snowflake refresh, on a tagged connection
     (OP-20). Unit: one dataset and date, or one season for season-level datasets.
   - A checkpoint makes a rerun load nothing twice.
   - Refresh each table at least once at the end of the load. Without the refresh Snowflake shows nothing new.
   - Skip zero-row files (R-018) and say how many were skipped.
   - Repeated plays across two date files must not become duplicate keys in one partition. Handle them per your
     task 3 decision and count how many you collapsed.
   - Every step returns a small summary (OP-21) carrying the dag/task/ds/run fields (OP-26).

7. **Evidence (FR-01, FR-40).**
   - For each loaded table, side by side: PyIceberg rows on `main`, Snowflake `select count(*)`, the row count from
     the source files for the same scope, the current snapshot id, and the partition spec. PyIceberg and Snowflake
     must be equal. Any difference from the source files must be explained by task 6's collapsed repeats or skipped
     files, with the numbers.
   - For plays, run the FR-40 acceptance query **in Snowflake**:
     `count(*)`, `count(distinct <play id>)`, `min(game_date)` and `max(game_date)`. Both counts must be over
     1,000,000 and equal.
   - Then rerun the loader and show it adds 0 rows in both PyIceberg and Snowflake.

8. **No API calls.** Show the month-to-date count in `ops.api_call_log` unchanged since task 1.

9. **README.** Add a "Design decisions" entry for R-017: publish and refresh are per table, so a failure partway
   through `publish_all` can leave some tables published and refreshed for a date while others are not. Reruns are
   safe: published tables return `already` and refresh is idempotent. Accepted for the capstone.

## Out of scope

dbt, the live poller, new API calls of any kind, changes to REQUIREMENTS.md, unpausing anything in the running
Astro instance on :8081.

## Report

Write `claude_work/reports/cbb-main-R-006-report.md` with each claim next to its command and output, the red-check
names from tasks 4 and 5, the task 3 decision, findings, and anything not verified. The last line is the measured
clock line. Commit with the request and requirement ids, including the staged register and this prompt if they are
still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-006
# R-006 — per-dataset partitions (R-015), branch audit checks keys (R-014), raw files loaded into Iceberg and visible in Snowflake
```
