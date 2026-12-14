# cbb-main-R-033 report: dbt names follow stg_cbbd__<entities>, orphans dropped, lineage documented

Request R-033. Requirements FR-30, NFR-02. No API calls (0). No logic changed.

## Baseline (task 1)
- `git log -1 --format=%h`: `6b838db`; `git status --short`: the staged register, REQUIREMENTS.md, notebook and the R-030 / R-033 prompts (Cowork's).
- `pytest -q`: 109 passed. `dbt build --exclude-resource-type test`: PASS=29 ERROR=0. `dbt test --exclude-resource-type unit_test`: PASS=48 WARN=4 ERROR=0 (`dq_box_score_delta_logged` 14, `dq_box_score_sum` 14, `dq_final_game_has_box_score` 3, `dq_plausible_scores_minutes` 1).
- Objects before (information_schema, BOOTCAMP): STG 15 (13 staging + 2 intermediate views), SNAP 3, MARTS 8, QUARANTINE 53 (stored test failures, `quarantine_games` and the shared test tables).

## Final name map (task 2)
Source `raw` -> `cbbd`. Staging moved to `dbt/models/staging/cbbd/` with `_cbbd__sources.yml` and `_cbbd__models.yml` (done with `git mv`).

| Today | New |
|---|---|
| stg_games | stg_cbbd__games |
| stg_team_game | stg_cbbd__team_games |
| stg_player_game | stg_cbbd__player_games |
| stg_plays | stg_cbbd__plays |
| stg_lines | stg_cbbd__lines |
| stg_broadcasts | stg_cbbd__broadcasts |
| stg_rankings | stg_cbbd__rankings |
| stg_teams | stg_cbbd__teams |
| stg_player_season | stg_cbbd__player_seasons |
| stg_ratings_adjusted | stg_cbbd__adjusted_ratings |
| stg_conferences | stg_cbbd__conferences |
| stg_conference_teams | stg_cbbd__conference_teams |
| stg_play_types | stg_cbbd__play_types |
| int_box_score_delta | int_box_score_deltas |
| int_player_game_z | int_player_games_z_scored |

All proposed names kept. `fct_` / `dim_` / `mart_` kept; the choice is documented in the README. Snapshots `snap_team`, `snap_player`, `snap_player_season` were not renamed; only their `ref()`s changed.

## References updated (task 3)
`ref()`s in models, snapshots and tests, `macros/dq_rules.sql`, `macros/cbb_raw.sql` (`source('cbbd', ...)`), the generic and unit tests (`_unit.yml`), `tests/test_dbt_run.py` (sources path), the README, and `docs/pipeline_map.html` (the staging box now reads `staging stg_cbbd__*`, `dbt/models/staging/cbbd`). `include/cbb/dbt_run.py` and the DAG name no models, so they did not change. `notebooks/explore_raw.ipynb` has no dbt model names. `git grep` for the old names, outside the R-007/R-033 prompts, the R-007 report and REQUIREMENTS.md (which still names `stg_games` in FR-30's wording and was not edited), returns nothing.

## Build and proof (task 4)
- `dbt build --exclude-resource-type test`: PASS=29 ERROR=0 (same as baseline). `dbt test --exclude-resource-type unit_test`: **PASS=48 WARN=4 ERROR=0**, the same four warnings with the same counts. Same test counts as the baseline: no difference. `pytest -q`: 109 passed.
- Row counts before -> after (`count(*)` on each object), all equal, 0 differences:

| Before | After | Rows before | Rows after |
|---|---|---|---|
| stg_games | stg_cbbd__games | 12,391 | 12,391 |
| stg_team_game | stg_cbbd__team_games | 17,226 | 17,226 |
| stg_player_game | stg_cbbd__player_games | 178,932 | 178,932 |
| stg_plays | stg_cbbd__plays | 4,015,494 | 4,015,494 |
| stg_lines | stg_cbbd__lines | 14,218 | 14,218 |
| stg_broadcasts | stg_cbbd__broadcasts | 9,991 | 9,991 |
| stg_rankings | stg_cbbd__rankings | 2,058 | 2,058 |
| stg_teams | stg_cbbd__teams | 730 | 730 |
| stg_player_season | stg_cbbd__player_seasons | 19,745 | 19,745 |
| stg_ratings_adjusted | stg_cbbd__adjusted_ratings | 730 | 730 |
| stg_conferences | stg_cbbd__conferences | 34 | 34 |
| stg_conference_teams | stg_cbbd__conference_teams | 1,251 | 1,251 |
| stg_play_types | stg_cbbd__play_types | 35 | 35 |
| int_box_score_delta | int_box_score_deltas | 17,185 | 17,185 |
| int_player_game_z | int_player_games_z_scored | 177,874 | 177,874 |
| dim_player (marts) | dim_player | 15,516 | 15,516 |
| dim_team (marts) | dim_team | 366 | 366 |
| dim_team_season (marts) | dim_team_season | 730 | 730 |
| fct_game (marts) | fct_game | 12,391 | 12,391 |
| fct_player_game (marts) | fct_player_game | 178,932 | 178,932 |
| fct_plays (marts) | fct_plays | 4,015,494 | 4,015,494 |
| fct_team_game (marts) | fct_team_game | 17,226 | 17,226 |
| mart_validated_games (marts) | mart_validated_games | 12,373 | 12,373 |
| snap_player (snap) | snap_player | 15,516 | 15,516 |
| snap_player_season (snap) | snap_player_season | 19,745 | 19,745 |
| snap_team (snap) | snap_team | 366 | 366 |

- **FR-40** on `fct_plays` is unchanged: the table holds 4,015,494 rows before and after, and `stg_cbbd__plays` also 4,015,494. (`count(distinct play_id)` was last measured equal, 4,015,494, in R-007; the pairs above show the table did not change.)
- Snapshot row counts: `snap_team` 366 -> 366, `snap_player` 15,516 -> 15,516, `snap_player_season` 19,745 -> 19,745. The snapshots selected from the renamed views and opened no new versions.

## Orphans dropped (task 5)
The orphans were found by comparing the live objects in the four dbt schemas with the relations in `dbt/target/manifest.json` (every model, snapshot and stored-failure test the project now defines). 47 orphans, all of them old names, dropped in `STUDENT_MALEX_CBB_STG` and `STUDENT_MALEX_CBB_QUARANTINE` only. `DAY1_GLUE`, the ops schema and the snapshot tables were not touched (a script assertion refused any orphan outside those two schemas).
- **15 views in `STUDENT_MALEX_CBB_STG`:** STG_BROADCASTS, STG_CONFERENCES, STG_CONFERENCE_TEAMS, STG_GAMES, STG_LINES, STG_PLAYER_GAME, STG_PLAYER_SEASON, STG_PLAYS, STG_PLAY_TYPES, STG_RANKINGS, STG_RATINGS_ADJUSTED, STG_TEAMS, STG_TEAM_GAME, INT_BOX_SCORE_DELTA, INT_PLAYER_GAME_Z.
- **32 stored-failure tables in `STUDENT_MALEX_CBB_QUARANTINE`**, named after the old models: the `UNIQUE_`, `NOT_NULL_`, `ACCEPTED_VALUES_`, `RELATIONSHIPS_` and `UNIQUE_COMBINATION_` tests on `STG_GAMES`, `STG_PLAYS`, `STG_TEAM_GAME`, `STG_PLAYER_GAME`, `STG_LINES`, `STG_BROADCASTS`, `STG_TEAMS`, `STG_RANKINGS`, `STG_PLAYER_SEASON`, `STG_RATINGS_ADJUSTED`, `STG_CONFERENCES`, `STG_PLAY_TYPES` (for example `UNIQUE_STG_GAMES_GAME_ID`, `RELATIONSHIPS_STG_PLAYS_GAME_ID__GAME_ID__REF_STG_GAMES_`).
- After the drop the schemas hold STG 15, SNAP 3, MARTS 8, QUARANTINE 53, the same object counts as the baseline.

## Lineage (task 6)
`dbt docs generate`: "Catalog written to .../dbt/target/catalog.json" (208 KB; `index.html` 1.8 MB). `dbt docs serve --port 8082` answered HTTP 200 on http://localhost:8082/. README explains both.
`dbt ls --select +fct_plays+ --resource-type model`:
```
cbb.marts.fct_plays
cbb.staging.cbbd.stg_cbbd__plays
```
Without `--resource-type` it also lists the source and the tests: `source:cbb.cbbd.plays_date`, `dq_domain`, `dq_relationships` and the unique / not_null / relationships / accepted_values tests on `fct_plays` and `stg_cbbd__plays`.
`dbt ls --select +mart_validated_games --resource-type model` (a wider graph):
```
cbb.marts.fct_game
cbb.intermediate.int_box_score_deltas
cbb.marts.mart_validated_games
cbb.quarantine.quarantine_games
cbb.staging.cbbd.stg_cbbd__games
cbb.staging.cbbd.stg_cbbd__lines
cbb.staging.cbbd.stg_cbbd__player_games
cbb.staging.cbbd.stg_cbbd__plays
cbb.staging.cbbd.stg_cbbd__team_games
cbb.staging.cbbd.stg_cbbd__teams
```

## cbb_daily (task 7)
**Not paused.** The work finished at about 9:51 AM Pacific, well before 3:45 PM, and `cbb_daily` stayed unpaused throughout. No DAG file or `dbt_run.py` changed, so `airflow dags test` was not run (0 API calls). Not verified: the 00:00 UTC scheduled run after the rename (first one is 2026-12-15 00:00 UTC); it runs `dbt build` with the new names and should create nothing under the old ones.

## Findings
1. **Renaming a model renames its stored test failures.** The 32 `QUARANTINE` tables are named after the test and model, so every rename leaves orphans there too; the clean-up has to cover that schema, not just staging and marts.
2. **REQUIREMENTS.md FR-30 still lists `stg_games`, `stg_plays`, `stg_player_stats`, `stg_team_stats`.** It was not edited (rule 9); the names no longer match the spec's wording. For Cowork to decide.
3. **`mart_validated_games` lineage is wide**, as expected: the rules read the staging views directly, not the facts, so the validated mart does not depend on a failed test of a fact.
4. The `int_` models sit in the `STG` schema, as before, since the project config puts the intermediate folder there. Not changed (a schema move is not a rename).

**Start 2026-12-14 9:42 AM / End 9:52 AM : 10:08**
