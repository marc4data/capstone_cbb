# cbb-main-R-005 report: Iceberg landing proven end to end; Snowflake read still blocked

Baseline: commit `fc7564e`, `git status` clean, `pytest -q` **67 passed** (this round's own run, not the 54 from milestone 1).
Round used 2 `cbb_daily` runs and 1 `/info` call.

## What was proven

| # | Claim | Evidence |
|---|---|---|
| 1 | `cbb_daily` for 2026-12-10 runs end to end on the Snowflake backend + Glue WAP | `airflow dags test cbb_daily 2026-12-10` in throwaway `AIRFLOW_HOME=/tmp/cbb_af`, twice: both `DagRun Finished ... state=success`, 0 errors in the log. The running instance's metadata DB was not touched. |
| 2 | Seven Iceberg tables in Glue `malex_cbb`, partitioned by `ds` | Table below (rows on `main`, current snapshot, spec). |
| 3 | OP-22: rerun of one date leaves one run-log row | `pipeline_run_log where ds='2026-12-10'` returned **1 row**, `airflow_run_id=manual__2026-12-13T07:46:18...` (the second run replaced the first). |
| 4 | OP-20/26: call log carries dag/task/ds/run | `api_call_log`, grouped by the tag: dag `cbb_daily`, ds `2026-12-10`, 7 extract tasks, 10 calls per run (games, games/media, games/players, games/teams, lines, rankings: 1 each; plays/date: 4), all status 200. |
| 5 | OP-27 queries work | Query 1 (per task, 24 s to 49 s): 8 Snowflake queries per extract task, `record_run` 16, 0 failed. Query 3 (cross-source join, 58 s): `cbb_daily | 2026-12-10 | manual__...07:46:18 | audit_failures 0 | api_calls 10 | api_errors 0 | api_secs 13.8 | sf_queries 24 | sf_failed 0`. |
| 6 | WAP leaves `main` untouched on a failed audit and publishes cleanly afterwards | Task 4 below. |

Glue tables (after the task-4 restore publish; `main` snapshot ids changed because the restore published a fresh snapshot of identical data):

| table | rows on main | main snapshot | partition spec |
|---|---:|---|---|
| raw_games | 143 | 8352115962186496527 | 1000: ds identity(1) |
| raw_games_media | 143 | 1472768811074999196 | same |
| raw_games_players | 284 | 3507500506055949060 | same |
| raw_games_teams | 284 | 3347704831355939090 | same |
| raw_lines | 143 | 5976763253078873972 | same |
| raw_plays_date | 89,905 | 5346911988226027257 | same |
| raw_rankings | 483 | 3527862313437187811 | same |

## Task 2: what the WAP flow does

- **Branch:** `audit_` + first 32 hex of sha256(`run_id|dataset`), one per table per run. A retry of the same run reuses it.
- **Stage:** create the table if missing (an empty first snapshot is appended so a base exists), create the branch from `main`, `overwrite` the `ds` partition on the branch. Snapshot properties record base id, row count, run.
- **Audit (`wap.audit`):** reads the branch back and checks row count equals the count staged, no null `record_json`, only this `ds`. `publish.audit_all` audits every table; if any fails it drops **all** branches and raises.
- **Publish:** one catalog commit per table asserting `main == base` and `branch == audited snapshot`, then points `main` at the snapshot and removes the branch. If main moved, it refuses.
- **Failed audit leaves:** no branch (abandoned) and `main` unchanged (shown below).

## Task 4: the audit going red

Run against the real tables with scratch run ids, `main` never touched until the restore.

- **A. Duplicate natural key, `verify` step:** one games row duplicated in a copy of the landing. `verify.verify_batch` -> **RED** `verify.AuditFailed: games: 1 duplicate keys`.
- **B. Same bad batch, verify bypassed, through the Iceberg audit:** staged 144 rows (clean 143) and `publish.audit_all` -> **GREEN**. See finding 1. Branches were then abandoned (none left).
- **C. Branch altered after staging (extra row appended to the games branch):** `wap.audit` and `publish.audit_all` -> **RED** `wap.AuditFailed: malex_cbb.raw_games: 144 rows in the staged partition, expected 143`. Before cleanup the 7 audit branches existed; after `audit_all` **none left**. `main` snapshot of all 7 tables unchanged (games `1247907865491468744` before and after).
- **D. Restore:** clean stage, audit and publish succeeded; games `main` `1247907865491468744` -> `8352115962186496527`, 143 rows, no branches left, all 7 row counts as in the table above.

## Task 5: Snowflake reading the Iceberg tables (D1): **blocked, not resolved**

- Tool: snowflake-connector-python, role ALL_USERS_ROLE, linked database `DAY1_GLUE` (type CATALOG-LINKED DATABASE, owner ACCOUNTADMIN).
- `show schemas` lists `malex_cbb`; `show tables in schema DAY1_GLUE."malex_cbb"` returns **0 rows**; `DAY1_GLUE.INFORMATION_SCHEMA.TABLES where table_schema ilike 'malex%'` lists only `lessons_snapshot_iceberg`, `stock_tickers_lab` (the class tables, schema `malex`).
- `select count(*) from DAY1_GLUE."malex_cbb"."raw_games"` ->
  `002003 (42S02): SQL compilation error: Object 'DAY1_GLUE."malex_cbb"."raw_games"' does not exist or not authorized.` (same with upper-case name).
- The tables have existed in Glue since 2026-12-11 (more than a day), so it is not short sync delay. Grants on schemas `malex` and `malex_cbb` are identical (OWNERSHIP ACCOUNTADMIN, USAGE and CREATE ICEBERG TABLE to ALL_USERS_ROLE). Polled 2 minutes earlier today with no change.
- Tried: show/select as above, `show grants`, `show databases`. Denied: `SYSTEM$CATALOG_LINK_STATUS` (needs MONITOR on the database) and, earlier, `ALTER DATABASE ... REFRESH`.
- Not tried (admin territory): creating or altering catalog integrations, linked databases or grants; creating a table from the Snowflake side; testing whether a PyIceberg-created table in the class `malex` namespace appears.
- **Request to forward to the instructor:** "Our Iceberg tables are in Glue namespace `malex_cbb` (tables `raw_games`, `raw_plays_date`, ...), written by PyIceberg. They do not appear in the linked database `DAY1_GLUE`, schema `malex_cbb`, for ALL_USERS_ROLE, although the schema is visible. Can you (a) grant MONITOR on `DAY1_GLUE` or tell us its sync interval, and (b) trigger a refresh / tell us what makes externally written tables (not created from Snowflake) show up in the linked database? Alternatively confirm the supported route for a student to land PyIceberg-written tables there." D1 is therefore still open. FR-01 acceptance is **not** verified.

## Task 6: plays already on disk (FR-40), no API calls

Files: `explore/raw/plays_date/*.jsonl.gz`, 334 files, 2024-11-04 to 2027-03-08. Field: `record.id` (play id). Season = year the season ends from the file date (July or later = next year; `season_of`). Repeated plays = the same `id` in two date files (unknown-tipoff games); no id repeats inside a file.

| season | rows | distinct play id | repeated rows |
|---|---:|---:|---:|
| 2025 (2024-25) | 1,029,212 | 839,382 | 189,830 |
| 2026 (2025-26) | 3,536,556 | 2,911,100 | 625,456 |
| 2027 (2026-27) | 1,310,691 | 1,039,286 | 271,405 |
| total | 5,876,459 | **4,789,768** | 1,086,691 |

2,473 of 10,961 games appear in two files. A single season (2026) has 2.9M distinct plays, so FR-40 (> 1,000,000, count equals distinct count) is met by one season; more historical seasons are not needed for FR-40.

## Task 7: config

`GET /info` through `CbbdClient` (no call consumed): `monthlyLimit 75000, usedCalls 5889, remainingCalls 69111`, reset 2027-01-01 (shared with football). `monthly_limit` set 70000 -> 75000 in `include/cbb/config.yaml` (and the stale "70,000" in the `budget.py` docstring); `backfill_ceiling` 55000 and `pool_reserve` 10000 untouched. 67 tests pass, budget tests 16 pass.

## Findings

1. **The Iceberg audit does not check duplicate keys (FR-06 gap).** FR-06 lists row counts > 0 on game days, non-null keys and no duplicate natural keys at the audit. Only the earlier `verify` task does keys; `wap.audit` compares the branch with the count it staged itself (a check that can only fail if the branch is modified after staging) plus null `record_json` and date. If `verify` is skipped or the rows arrive differently, duplicates reach `main` (case B). Also no "row count > 0 on game days" check. Suggest moving key checks into the branch audit (needs typed key columns or parsing `record_json`).
2. **FR-03 not met:** tables are partitioned by `ds` only, not `season` and `game_date` (or `season` and `week`). Interim layout was a known choice; needs the data models.
3. **Publish is per table, not atomic across the 7 tables.** A failure midway through `publish_all` would leave some tables published for the date. (Reruns are safe: published tables return `already`.)
4. **Observability queries are slow (49 s and 58 s)** and query 1 groups by `ds` and task, so two runs on one date are merged (8 queries per extract task = 4 per run). Query 3 joins on run id and is per run.
5. **API-date oddity:** play files exist for dates up to 2027-03-08, later than today (2026-12-13). The counts above include them as returned.
6. Previously noted: REQUIREMENTS.md says 70,000 calls; the API reports 75,000 (config now matches the API). Betting `lines` are ingested although spec section 2 puts betting out of scope.

## Not verified, and why

- FR-01 Snowflake count on the Iceberg tables (task 5, blocked).
- `airflow dags test` does not exercise the scheduler, retries or the Astro instance; `cbb_daily` remains paused there.

## API calls this round (from `ops.api_call_log`, run ids `...07:44:11` and `...07:46:18`)

20 CBBD calls (10 per run) + 1 `GET /info` (free). Pool after: 5,889 used of 75,000.

## Addendum: Snowflake read resolved (same round, after Marc's follow-ups)

Tests, each on a throwaway table that was dropped afterwards:

| Test | Result |
|---|---|
| Table created from Snowflake (`create iceberg table`) | Appears in Glue at once; PyIceberg reads it and appends to it |
| PyIceberg append to that table | Snowflake shows it only after `alter iceberg table ... refresh` (not within 60 s) |
| Table created by PyIceberg, in `malex_cbb` or in `malex` | Never visible in Snowflake (6 minutes polled); `alter ... if exists ... refresh` is a no-op; registering with `CATALOG_TABLE_NAME` fails: "Column definitions are required ... in a Catalog-Linked Database" |
| WAP on a Snowflake-created table | Staged branch invisible to Snowflake (count 0); after publish + refresh 5 rows; an unpublished second branch leaves it at 5; rerunning the date with 7 rows replaces the partition (7) |

Change made (D1 resolved: dedicated namespace `malex_cbb` kept): `setup_snowflake.py` creates the seven raw tables from `wap.SCHEMA`
(`include/cbb/iceberg/ddl.py`); `publish_all` refreshes each table after `main` moves and fails the task if a refresh fails;
`wap_publish` runs it on a tagged connection (OP-20). The seven PyIceberg-created tables were dropped from Glue and recreated from Snowflake.
5 new tests (72 pass); 6 staged breaks, all red.

**FR-01 acceptance** (`airflow dags test cbb_daily 2026-12-10`, success; PyIceberg count on `main` vs `select count(*)` in Snowflake):
raw_games 143/143, raw_games_media 143/143, raw_games_players 284/284, raw_games_teams 284/284, raw_lines 143/143,
raw_plays_date 89,905/89,905, raw_rankings 483/483. No audit branches left; one run-log row. API calls: 10 more (30 total this round).

Finding 1 above stands (Iceberg audit has no duplicate-key check). The instructor message is no longer needed for the visibility problem.
