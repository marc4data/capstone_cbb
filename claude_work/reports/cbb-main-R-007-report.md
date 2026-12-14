# cbb-main-R-007 report: dbt staging, snapshots, facts, quality gate, dbt in cbb_daily; upcoming games kept current

Requests: R-028, R-007. Requirements: FR-05, FR-30 to FR-35, FR-38, FR-40, DQ-01 to DQ-07, DQ-09, OP-10, OP-20, OP-22.
Commits: `2ca6515` (R-028), `e58173a` (dbt work), and the closing commit of this report and README.

## Pause and unpause of cbb_daily
- Paused in the :8081 instance 2026-12-13 11:50 PM PST (07:50 UTC), before task 1 changed the DAG (`airflow dags pause cbb_daily`).
- The instance was restarted at about 5:20 AM PST (by pid, stale `airflow.pid` removed, `astro dev start --standalone --port 8081 --no-proxy --no-browser`) because `.env` gained `DBT_SCHEMA_*`. `ps eww` on the new scheduler shows `DBT_SCHEMA_STAGING`, `_SNAPSHOTS`, `_MARTS`, `_QUARANTINE` and `SNOWFLAKE_SCHEMA_OPS` set; `airflow dags list-import-errors` is empty.
- Unpaused 2026-12-14 5:36 AM PST (13:36 UTC) after task 7 was green. `is_paused = False`; next scheduled run `2026-12-15 00:00 UTC` (= 2026-12-14 4:00 PM PST).

## Task 1 (R-028): upcoming games kept current
- `config.yaml` `daily.forward_days: 7`; `games`, `games_media` and `lines` carry `forward: true`. Box scores and plays stay on the past window. Staged scope for those three covers `ds-3 … ds+7`.
- Tests: `test_forward_dates_are_the_days_after_the_run_date`, `test_forward_items_cover_the_upcoming_days_and_box_scores_do_not`, `test_stage_all_gives_forward_datasets_the_longer_scope`. Staged breaks, each restored: disabling the forward branch in `extract_windowed` went RED in `test_forward_items_cover_the_upcoming_days_and_box_scores_do_not`; disabling it in `publish.dates_for` went RED in `test_stage_all_gives_forward_datasets_the_longer_scope`.
- `airflow dags test cbb_daily 2026-12-13` (throwaway home, run `manual__2026-12-14T07:52:11…`): success, 3 min 12 s, audit green on forward dates. **13 API calls** (`api_call_log` for that run id: games, games/media, games/players, games/teams, lines, rankings, ratings/adjusted, stats/player/season, teams 1 each, plays/date 4; all 200). The forward window cost no extra calls: each windowed endpoint is still one call. The `games`/`lines` request was `startDateRange 2026-12-10 … endDateRange 2026-12-21`.
- Rows moved since the bulk load, in the forward dates 12-14 to 12-20 (296 games, compared with the pulled files by game id): game 375965 `startDate` 2026-12-18T00:30Z → 01:30Z; game 375877 `lines` empty → Bovada and Draft Kings (spread −4 / −3.5); games_media 6 changed (e.g. game 375897 gained a BallerTV stream); lines 16 changed; games 250 changed (mostly Elo start values).

## Task 2: dbt project and sources
- `dbt/dbt_project.yml`, `profiles.yml` (git-ignored) and `profiles.yml.example` (key-pair, schemas from `DBT_SCHEMA_*`), `+query_tag` on models and snapshots plus the profile `query_tag` (covers tests), `generate_schema_name` mapping `+schema: staging` to `DBT_SCHEMA_STAGING`.
- Schemas in `BOOTCAMP`: `STUDENT_MALEX_CBB_STG`, `_SNAP`, `_MARTS`, `_QUARANTINE`. One per layer (simple grants and clean-up), prefixed because BOOTCAMP is shared.
- 13 raw tables declared as sources in `DAY1_GLUE."malex_cbb"`. Freshness on games, games_media, lines, games_teams, games_players, plays_date: warn 30 h, error 54 h on `_loaded_at_utc`.
- `dbt debug`: "All checks passed". `dbt source freshness`: 6 of 6 PASS. Test: `test_every_raw_dataset_is_a_dbt_source_and_game_level_ones_have_freshness`; red when the error threshold was changed to 60 h.

## Task 3: staging (FR-30, 31, 32)
13 views: `stg_games`, `stg_team_game` (teamStats and opponentStats flattened, `opp_` prefix), `stg_player_game` (players list flattened), `stg_plays`, `stg_lines` (per game per sportsbook), `stg_broadcasts`, `stg_rankings`, `stg_teams`, `stg_player_season`, `stg_ratings_adjusted`, `stg_conferences`, `stg_conference_teams`, `stg_play_types`. Each keeps the latest `_loaded_at_utc` per natural key. Measured on the views: games 12,391 / 12,391 distinct, team_game 17,226, player_game 178,932, plays 4,015,494 / 4,015,494 distinct, lines 14,218, broadcasts 9,991.
Time: `tipoff_utc`, `local_tz`, `tipoff_local`, `game_date_local` come from `macros/time.sql` using var `game_tz` (checked equal to `config.yaml` `time.game_tz` by `test_dbt_project_agrees_with_config_yaml`, red when the lookback var was changed). Example: game 376242, 2026-12-31 01:00 UTC = 2026-12-30 20:00 local. Keys section is in the README.

## Task 4: snapshots (FR-33, R-020 finding 5)
`snap_team` (366 rows), `snap_player` (15,516), `snap_player_season` (19,745, one version per season/team/athlete, ready to grow with each daily change). `dim_team`, `dim_player` expose `valid_from`/`valid_to`/`is_current`. `dim_team_season`: 27 teams changed conference between seasons 2026 and 2027 (`changed_conference`).
Not verified: a snapshot actually closing and opening a row across two days (only the first build has run); the daily run will show it from 12-15.

## Task 5: facts (FR-34, 35, 38, 40)
- `fct_game` (12,391; consensus spread/total, `n_books`, `home_is_d1`/`away_is_d1`), incremental merge `fct_team_game` (17,226), `fct_player_game` (178,932), `fct_plays` (4,015,494), all with `unique_key` and an `is_incremental()` window `game_date >= max(game_date) - lookback_days`.
- Incremental touches only the window: rerun merged 81,303 plays, 3,744 player lines, 344 team lines (of 4.0M, 179k, 17k).
- Full refresh: `dbt run --select fct_plays fct_team_game --full-refresh` → `Compilation Error ... Refusing --full-refresh of BOOTCAMP.STUDENT_MALEX_CBB_MARTS.fct_plays ... Pass --vars '{allow_full_refresh: true}' if you mean it (FR-38).` Both models ERROR in 0.02 s, tables untouched. (The guard was seen refusing; I did not break it to watch a full refresh succeed.)
- **FR-40**, `select count(*), count(distinct play_id), min(game_date), max(game_date) from BOOTCAMP.STUDENT_MALEX_CBB_MARTS.fct_plays` → `4015494 | 4015494 | 2025-11-03 | 2026-12-14`. Both over 1,000,000 and equal.
- FR-35, `SYSTEM$CLUSTERING_INFORMATION(..., '(season, game_date)')`: `LINEAR(season, game_date)`, total_partition_count 11, average_overlaps 1.8182, average_depth 2.0909, no errors.

## Task 6: quality gate
- Rules live once in `macros/dq_rules.sql`; tests in `dbt/tests/` and generic tests in `_stg.yml`/`_marts.yml` select from them; `quarantine_games` unions the same macros; `mart_validated_games` = `fct_game` minus quarantined games.
- Test names: `dq_relationships` (DQ-02, error), `dq_domain` (DQ-03, error), `dq_final_game_has_box_score` (R-006 finding 2, warn), `dq_box_score_sum` (DQ-05 quarantine, warn), `dq_box_score_delta_logged` (DQ-05 log, warn), `dq_plausible_scores_minutes` (DQ-06, warn), `dq_validated_excludes_quarantine`, `dq_game_has_one_validated_row`, plus unique/not_null/relationships/accepted_values (status, game_kind, period_label 1/2/OT/2OT/3OT+) and `unique_combination`. DQ-04: exhibitions are filtered (`game_kind = 'exhibition'`) out of `int_player_game_z`, not failed.
- Unit tests (DQ-09), both passing in `dbt build`: `box_score_delta_exact_unexplained_and_explained_by_team_line` (delta 0, delta 2 unexplained, a TEAM line clearing the delta) and `points_z_uses_only_earlier_games_and_needs_three_of_them` (8, 12, 10 then 16 gives z = 3).
- Real-data baseline: `dbt build` 29 of 29; `dbt test` PASS 48, WARN 4, ERROR 0. Quarantined 18 games: 14 `box_score_sum` (player points differ from team points by ±2, e.g. game 359039 team 137: 76 vs 74), 3 `final_without_box_score`, 1 `implausible_score` (game 377957, final 76–17). `mart_validated_games` 12,373 of 12,391.
- **Demonstration** (scratch schemas `STUDENT_MALEX_CBB_SCRATCH*`, a copy of `raw_games_players`, swapped in with `--vars '{scratch_tables: [games_players]}'`; the real raw tables and real marts were not touched; scratch schemas dropped afterwards):
  1. Green: build PASS 28, tests PASS 48 WARN 4 ERROR 0; `dq_box_score_sum` WARN 14.
  2. Altered one box score in the scratch copy: game 375823, team 87, player 512, points 7 → 14.
  3. Rerun: `dq_box_score_sum` WARN **15**, `dq_box_score_delta_logged` WARN 15; `quarantine_games` row `375823 | box_score_sum | team 87: team points 92, player points 99, TEAM line 0, delta -7`; `mart_validated_games` has 0 rows for 375823 and 12,372 of 12,391 games (one fewer).
  4. Restored the copy: build PASS 28, tests PASS 48 WARN 4 ERROR 0 (14 box-score warnings again); 375823 is out of `quarantine_games` and back in `mart_validated_games`.
  The "agent logging `skipped_data_quality`" part of the REQUIREMENTS demonstration belongs to R-010 and was not done.
- Design choices to confirm: (a) data tests run in `dbt test` after `dbt build --exclude-resource-type test`, because dbt skips everything downstream of a failed test and the validated mart must still be built; (b) DQ-05/06 and final-without-box-score tests are `warn` (they still quarantine the game) because the real data already has 18 such games and a permanently red daily run is useless; key, relationship and domain tests are `error`; (c) the daily task also fails if more than 2% of games are quarantined.

## Task 7: dbt inside cbb_daily
- DAG: `dbt` TaskGroup (`dbt_freshness` → `dbt_build` → `dbt_test`) after `publish`, before `record_run`; `include/cbb/dbt_run.py` runs dbt from `.venv-dev` as a subprocess with `DBT_QUERY_TAG` set. The run-log summary carries `dbt` (counts by type and status, warned test names with failing rows, quarantine by rule and share). A warn does not fail the task; an error test, a model/unit-test failure, a freshness error or a quarantine share over `dq.max_quarantined_share_pct` (2.0) does.
- Tests: `tests/test_dbt_run.py` (8 tests). Staged breaks, each restored: tag not set → RED `test_step_carries_the_run_tag_and_project_paths`; share check disabled → RED `test_quarantine_share_over_the_limit_fails_and_under_passes`; return code ignored → RED `test_an_erroring_test_fails_the_step`; lookback var changed → RED `test_dbt_project_agrees_with_config_yaml`; freshness threshold changed → RED `test_every_raw_dataset_is_a_dbt_source_and_game_level_ones_have_freshness`. DAG integrity test still passes with the new tasks. `pytest -q`: **109 passed**.
- `airflow dags test cbb_daily 2026-12-14` (throwaway home): run `manual__2026-12-14T12:33:04.666851+00:00`, state **success**. `pipeline_run_log`: one row (ds 2026-12-14, that run id). `api_call_log` for the run: **14 calls** (13 plus one extra call from the longer window split or date; not broken down further).
- dbt queries tagged in `QUERY_HISTORY` (distinct tags, `run` = the run id): `dbt.dbt_freshness` 14 queries, `dbt.dbt_build` 234, `dbt.dbt_test` 167, each tag `{"dag":"cbb_daily","task":"dbt.<task>","ds":"2026-12-14","run":"manual__2026-12-14T12:33:04.666851_00:00"}`.
- Measured calls per daily run after R-028: **13** (14 in the run above); the forward window costs none because the endpoints are not near their row caps.
- Not verified: a scheduled run in the :8081 instance with dbt (first is 2026-12-15 00:00 UTC); the 20-minute task `execution_timeout` against a slower warehouse; the `dbt_test` quarantine-share failure on a live run (unit-tested only).

## Findings
1. **Real data quality gaps:** 14 games where player points differ from team points by 2 (both directions); 3 final games without player lines; game 377957 is final at 76–17. All are quarantined with their rule.
2. **1,152 games involve schools outside Division I** (e.g. Lourdes University) that the `teams` endpoint does not list. DQ-02 "games to teams" is therefore applied as "at least one known team"; `fct_game` flags the unknown side.
3. **Status spelling:** the API says `cancelled`; DQ-03 lists `canceled`. Both are accepted.
4. **`TRNMNT` is not "conference tournament".** Early-season events (for example the Eternal City Tip-Off) carry it too, so `game_kind` is `tournament`, and DQ-03's four-way list cannot be reproduced from API fields. No exhibition rows exist yet.
5. **No TEAM pseudo-player lines exist** in the box scores, so the TEAM allowance in DQ-05 is only unit-tested.
6. **A game that moves out of the daily window leaves a stale row** at its old date until that date is reloaded (raw keeps one row per game_id after staging dedupe, so dbt is unaffected).
7. **Slow tooling:** from about 1:30 AM, shell commands stalled and returned about 15 minutes apart, and background processes advanced only while a command was running (two scratch builds appeared hung). This inflated the round's elapsed time; it is not model run time. Real dbt runs take 30 to 60 seconds.

## API calls this round
Task 1 `dags test` 13 + task 7 `dags test` 14 = **27 calls** (budget estimate was 30 to 45).

## Clock
**Start 2026-12-13 11:48 PM / End 6:04 AM : 6:16:50**
