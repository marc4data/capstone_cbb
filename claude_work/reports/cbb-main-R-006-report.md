# cbb-main-R-006 report: per-dataset partitions, a real branch audit, and the pulled raw files loaded into Iceberg and visible in Snowflake

Requests: R-015, R-014, R-006 (with R-016, R-017, R-018). Requirements: FR-01, FR-02, FR-03, FR-04, FR-06, FR-40, OP-21, OP-26.
Outcome: **everything in the prompt is met.** FR-01, FR-03 and FR-40 are shown below with output. No CBBD API call was made.

## Task 1: baseline

- `git log -1 --format=%h` at the start: `c1c0107`. `git status --short`: only `claude_work/cbb_request_register.md` and `claude_work/prompts/cbb-main-R-006.md` (staged, Cowork's).
- `pytest -q` at the start: **72 passed** (this run). At the end: **91 passed**.
- Snowflake `ops.api_call_log`, rows with `called_at_utc >= 2026-12-01`: **50**, latest `2026-12-14 00:18:18 UTC` (the R-005 run). This is the count task 8 compares to. (The 5,054 backfill calls of 2026-12-12 went to the file call log, not to Snowflake.)

## Task 2: throwaway partition test (R-015 first test): passed

Two throwaway tables created from Snowflake in `malex_cbb`, both dropped afterwards (Glue showed none left).

- **(a)** `create iceberg table ... ("season" INT, "game_date" DATE, "game_id" BIGINT, ...) partition by ("season","game_date")` accepted. PyIceberg spec: `1000: season: identity(1), 1001: game_date: identity(2)`; column types `int`, `date`, `long`.
- **(b)** A PyIceberg branch overwrite filtered on one `game_date`, published and refreshed. Snowflake per partition before: `12-10 -> 5, 12-11 -> 3`; while only staged: unchanged; after publish + refresh: `12-10 -> 7, 12-11 -> 3` (the other partition untouched). A date-range overwrite `[12-10, 12-12)` with 2 rows left exactly those 2 rows (this is the filter the daily window and the loader use).
- **(c)** `partition by ("season","week")` accepted (`1000: season, 1001: week`); a season-wide overwrite replaced 6 rows with 12 (3 weeks x 4).

## Task 3: per-dataset schemas and partitions (R-015)

`include/cbb/iceberg/datasets.py` defines one schema and partition spec per dataset and drives both PyIceberg and the Snowflake DDL (`include/cbb/iceberg/ddl.py`). The 7 old Glue tables (`raw_games`, `_media`, `_players`, `_teams`, `raw_lines`, `raw_plays_date`, `raw_rankings`) were dropped and the 12 in-scope tables recreated through `scripts/setup_snowflake.py`. Nothing outside `malex_cbb` was touched. (Snowflake still held the old definitions of the first seven, because they had been created from Snowflake in R-005 and `create ... if not exists` skipped them; they were dropped from the Snowflake side first. The `raw_lines` table is gone from both.)

| table | typed columns (plus FR-02 envelope and `record_json`) | partition | natural key |
|---|---|---|---|
| raw_games | season, game_date, game_id, status | season, game_date | game_id |
| raw_games_media | season, game_date, game_id | season, game_date | game_id |
| raw_games_teams, raw_games_players | season, game_date, game_id, team_id | season, game_date | game_id, team_id |
| raw_plays_date | season, game_date, game_id, play_id | season, game_date | play_id |
| raw_rankings | season, week, poll_type, team_id | season, week | season, week, poll_type, team_id |
| raw_teams | season, team_id | season | season, team_id |
| raw_stats_player_season | season, team_id, athlete_id | season | the three |
| raw_ratings_adjusted | season, team_id | season | season, team_id |
| raw_conferences, raw_conferences_history | conference_id | none | conference_id |
| raw_plays_types | play_type_id | none | play_type_id |

**Decision: `game_date` is the UTC date of the record's own start timestamp** (`startDate` for games and box scores, `gameStartDate` for plays), not the date the API was called with and not a local date. Reasons: times stay UTC (FR-32), so a game has one `game_date` however it was fetched, and the US/Eastern date is derived in dbt. For the repeated plays (R-003, R-005), both copies of a play carry the same `game_date`, so they land in the same partition and collapse to one row per play id (the latest `_loaded_at_utc`). A load replaces a window of dates; rows the API returned for a date outside the window (the next day's unknown-tip-off games) are dropped and counted, because that day's own load brings them. Recorded in README "Design decisions".

Typed columns are nullable on purpose, so a null key reaches the audit and fails there by name.

## Task 4: staging never creates a table

`wap.stage` now loads the table and raises `wap.TableMissing` ("create it with scripts/setup_snowflake.py") if it is missing.

- Command: `wap.stage(cat, "malex_cbb.raw_not_created", "games", ...)` against the real Glue catalog. Output: **RED `wap.TableMissing: malex_cbb.raw_not_created does not exist in the catalog. Snowflake creates every raw table: create it with scripts/setup_snowflake.py ...`**; the list of tables in Glue was unchanged and `raw_not_created` was not in it.
- Check that goes red in the tests when the guard is removed: `tests/test_wap.py::test_staging_never_creates_a_table`.

## Task 5: the branch audit checks the data (R-014)

`wap.audit` reads the staged branch and fails by name: `row_count`, `null_key`, `duplicate_key`, `null_record`, `empty_game_day`. Keys come from the typed columns. `empty_game_day` applies to plays and box scores: every date in the load's scope that has a completed (`status = final`) game in the games table (the games branch staged in the same run, or games on main) must have rows. Dates with no completed game pass.

Staged breaks on scratch tables created through Snowflake (`r006_games`, `r006_plays`, dropped afterwards), real catalog. Base published first: completed games on 12-10 and 12-11, a scheduled game on 12-12, plays on 12-10 (2 rows) and 12-11 (1 row).

| Break | Result |
|---|---|
| (a) duplicated play id (row appended to the branch, past the stage-time collapse) | **RED, checks `['row_count', 'duplicate_key']`**: "4 rows in the staged scope, expected 3; duplicate_key: 1 natural keys ['play_id'] appear more than once". `duplicate_key` alone: `tests/test_wap.py::test_audit_names_a_duplicate_key` |
| (b) null game id (games row without an id) | **RED, check `['null_key']`**: "1 rows with a null in the natural key ['game_id']" |
| (c) plays with no rows on 12-11, which has a completed game (through `publish.audit_all`, as the daily DAG audits) | **RED, check `['empty_game_day']`**: "no rows on 1 date(s) with completed games: ['2026-12-11']"; branches left afterwards: none |
| (d) window 12-10..12-19 with rows only on 12-10 and 12-11 (12-12 scheduled, 12-13..12-19 nothing) | **GREEN, as intended**: 3 rows pass |

`main` snapshot ids of both scratch tables were identical before and after (a) to (c) (`r006_games 983929268291923596`, `r006_plays 4740180088752646740`).

Note: `stage` collapses repeated keys by design, so a duplicate can only reach the audit from something that writes to the branch another way. The audit check is the second line of defence, and (a) shows it fires.

## Task 6 and 7: the bulk load (R-006) and the evidence

Loader: `scripts/load_raw.py` (`include/cbb/load/raw_loader.py`). Units: one dataset and season, one calendar month of game dates for plays (a season of plays is about 3 million rows), or `all`. Each unit goes through `stage`, `audit` (with completed dates from games on main) and `publish`; a checkpoint row in `ops.iceberg_load_checkpoint` follows; each loaded table is refreshed in Snowflake after its units. It runs on a tagged connection (`dag=cbb_backfill`, `task=load_raw`) and prints one JSON summary per unit carrying dag/task/ds/run. Scope: CORE + SHOULD endpoints, seasons 2026 and 2027; season 2025 not loaded; betting `lines` removed from the daily config and from Glue/Snowflake (R-016).

Plan (`python scripts/load_raw.py --dry-run`): 27 units, 4,948,062 source rows, **85 zero-row play files skipped** (the future-dated files, R-018).

Evidence (`/tmp/r006_evidence.py` over the unit summaries and the tables; "source" counts the rows in the scoped files):

| table | source rows | collapsed repeats | outside window | = loaded | PyIceberg `main` | Snowflake `count(*)` | main snapshot | partition spec |
|---|---:|---:|---:|---:|---:|---:|---|---|
| raw_games | 12,471 | 80 | 0 | 12,391 | 12,391 | 12,391 | 3589166526442449713 | season, game_date |
| raw_games_media | 12,471 | 80 | 0 | 12,391 | 12,391 | 12,391 | 123317093152089814 | season, game_date |
| raw_games_teams | 23,122 | 6,172 | 0 | 16,950 | 16,950 | 16,950 | 3810384192187199921 | season, game_date |
| raw_games_players | 29,488 | 12,538 | 0 | 16,950 | 16,950 | 16,950 | 6333690852590011442 | season, game_date |
| raw_plays_date | 4,847,247 | 890,281 | 6,580 | 3,950,386 | 3,950,386 | 3,950,386 | 7391727124366387513 | season, game_date |
| raw_rankings | 2,116 | 58 | 0 | 2,058 | 2,058 | 2,058 | 2924405186590621663 | season, week |
| raw_teams | 730 | 0 | 0 | 730 | 730 | 730 | 7481671553874035578 | season |
| raw_stats_player_season | 19,584 | 0 | 0 | 19,584 | 19,584 | 19,584 | 6410348315631767379 | season |
| raw_ratings_adjusted | 730 | 0 | 0 | 730 | 730 | 730 | 7084357436041479294 | season |
| raw_conferences | 34 | 0 | 0 | 34 | 34 | 34 | 4973511772370464757 | none |
| raw_conferences_history | 34 | 0 | 0 | 34 | 34 | 34 | 6584246517374841506 | none |
| raw_plays_types | 35 | 0 | 0 | 35 | 35 | 35 | 8199991322802636340 | none |

PyIceberg equals Snowflake on all 12 tables, and for every table source − collapsed − outside window = loaded. No audit branches left on any table.

**FR-40 (Snowflake, run against `DAY1_GLUE."malex_cbb"."raw_plays_date"`):** `select count(*), count(distinct "play_id"), min("game_date"), max("game_date")` returned **3,950,386 | 3,950,386 | 2025-11-03 | 2026-12-12**. Both counts are over 1,000,000 and equal. Per season: 2026 = 2,911,100 rows / 2,911,100 distinct, 2027 = 1,039,286 / 1,039,286, matching the distinct-id counts measured in R-005 from the files. (The acceptance query in REQUIREMENTS.md names `fct_plays`; that mart does not exist yet, so this is the same measurement on the raw table.)

**Rerun adds nothing:** `python scripts/load_raw.py` again returned `units_total 27, units_loaded 0, rows_loaded 0`; PyIceberg total 4,032,273 and Snowflake total 4,032,273 (the sum of the table above), and the `main` snapshot ids of `raw_plays_date` and `raw_games` were unchanged. The checkpoint holds 27 rows (source 4,948,062, loaded 4,032,273).

## Task 8: no API calls

`ops.api_call_log` rows with `called_at_utc >= 2026-12-01`: **50, latest `2026-12-14 00:18:18 UTC`**: the same as task 1.

## Task 9: README

Design decisions added: per-dataset tables and partitions, the `game_date` decision, Snowflake creates every table, the branch audit checks, **R-017** (publish and refresh are per table; a failure partway can leave some tables published for a date; reruns are safe; accepted), and the bulk load units and checkpoint.

## Guards watched failing (staged breaks, each restored; 90 tests pass after)

RED: audit `duplicate_key` (`test_audit_names_a_duplicate_key`), `null_key` (`test_a_failed_audit_loads_nothing_and_records_no_checkpoint`), `empty_game_day` (`test_plays_on_a_day_with_completed_games_are_required`), `row_count` (`test_audit_all_drops_every_branch_when_one_audit_fails`); stage never creates a table (`test_staging_never_creates_a_table`); stage scope replace and collapse of repeats (`test_load_collapses_repeats_...`); rows outside the window dropped (`test_repeated_play_ids_collapse_to_the_latest_copy_and_rows_outside_the_window_are_dropped`); scope must match the dataset (`test_scope_must_match_the_dataset`); loader checkpoint skip (`test_a_rerun_loads_nothing_and_refreshes_nothing`), refresh after load, abandon on failed audit, zero-row files skipped; DDL partition clause (`test_raw_table_ddl_comes_from_the_pyiceberg_schema`).

**Three breaks came back green. They were test gaps, now closed:** (1) completed dates outside the staged window must not be required, (2) `audit_all` must take completed dates from the games branch staged in the same batch, and (3) the audit and completed-dates reads must go through the S3 retry. Tests added (`test_completed_dates_outside_the_staged_window_are_not_required`, `test_audit_all_takes_completed_dates_from_the_games_staged_in_the_same_batch`, `test_the_audit_and_the_completed_dates_reads_go_through_the_retry`); each break now goes red. The S3 read retry was added after the first load crashed; breaking it (retry any exception, or never re-raise the last failure) goes red in `test_a_transient_read_failure_is_retried_but_other_errors_and_the_last_failure_are_not`. 91 tests pass.

## Findings

1. **The pulled box-score and games files hold repeated rows.** `games_teams` has 23,122 source rows for 16,950 distinct (game, team) keys (6,172 repeats); `games_players` 29,488 for 16,950 (12,538); `games` and `games_media` 80 each. This is consistent with the overlapping windows re-pulled after the cap fix in milestone 1, but the cause was not traced to specific files this round. Loading collapses them to the latest copy; the counts are above.
2. **Box scores exist for 8,475 games (16,950 / 2) of 12,391 loaded games.** Not all of the rest are completed; the audit only requires a date to have box-score rows, not every game. A per-game gap check is not built.
3. **A transient S3 failure killed the first load attempt** (`OSError: AWS Error INTERNAL_FAILURE during GetObject`, while reading the games table for the plays audit). `read_with_retry` now retries OSError on the audit and completed-dates reads up to 4 times with a backoff. The loader resumed from its checkpoint with nothing lost.
4. **The loader's network reads can hang with no timeout when the machine sleeps** (the machine was off for part of this round; two attempts stalled at 0% CPU with no output for 30+ minutes and were killed and resumed). No code fix this round; the checkpoint makes a kill and restart safe.
5. **Season 2027's games and plays stop at 2026-12-12** (the last non-empty pulled date); 2026-12-13 onward are the 85 zero-row files. Season 2025 is not loaded.
6. **Plays dates:** `raw_plays_date` covers 2025-11-03 to 2026-12-12 (seasons 2026 and 2027).

## Not verified, and why

- `dbt build`: the `dbt/` folder holds only `dbt_project.yml` (no models yet), so there is nothing to build this round.
- The daily DAG was not run again after the schema change. The unit tests cover `stage_all`, `audit_all` and `publish_all` against SQLite, and the DAG file changed (`wap_stage` takes the plan; `wap_audit` passes the games table), but no `airflow dags test cbb_daily` run was done in this round, since that would spend about 10 API calls, against the "zero calls" rule.
- No stage/audit/publish timing was measured; the unit sizes (month for plays) were chosen for memory, not tuned.

## Clock

Start 2026-12-13 4:40 PM / End 2026-12-13 10:12 PM, elapsed 5:32:13 (332:13) of wall time. The machine was off or asleep for part of that, so the elapsed time overstates the working time.

**Start 2026-12-13 4:40 PM / End 10:12 PM : 332:13**
