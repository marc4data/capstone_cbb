# cbb-main-R-007 — dbt: staging, snapshots, facts and the quality gate, run daily from cbb_daily; upcoming games kept current

**Session:** `main` · **Requests:** R-028, then R-007 · **Requirements:** FR-05, FR-30 to FR-35, FR-38, FR-40, DQ-01 to DQ-07,
DQ-09, OP-10, OP-20, OP-22
**Estimated run time:** 2.5–4.5 hours. This is the largest round so far; build it in the order below and commit after each
numbered task. **CBBD API calls: about 30–45** (R-028's window change, plus two or three `cbb_daily` runs).
If it is still running when a reply is due, follow the long-live-job rule in CLAUDE.md: one progress line, what is proven,
which task is next, no handoff cell yet.

Read `CLAUDE.md` first, especially the new known traps: `cbb_daily` is **unpaused** and spends about 13 calls per scheduled
run at 00:00 UTC (4 PM Pacific); the instance reads `.env` only at start. Then read the R-020 report and REQUIREMENTS.md
sections 5.4, 5.5 and 6.

## Rules for this round

- **Pause `cbb_daily` in the :8081 instance before task 1 changes the DAG**, and unpause it again only after task 7 is green.
  Report both times. If the round ends early, leave it paused and say so.
- dbt runs from `.venv-dev`. Every dbt query carries the run tag `{dag, task, ds, run}` as its Snowflake `query_tag`
  (OP-20). Hand runs use `dag=manual`.
- dbt builds into the writable database `BOOTCAMP`, never into `DAY1_GLUE`. Choose the schema names (one per layer is
  the default: staging, snapshots, marts, quarantine), say why in the README, and keep them in `.env` / `profiles.yml`,
  not in code.
- Every new test or guard is watched failing, by name, then restored (Definition of done).

## Tasks

1. **R-028: keep upcoming games current.** Today the daily window is `ds − 3 days … ds`, so a game scheduled for next week
   is refreshed only when its date enters the look-back. Start times, TV networks and lines for those games never update.
   - Add a forward window (default 7 days, in `config.yaml`) for `games`, `games_media` and `lines` only. Box scores and
     plays stay on the past window.
   - The R-014 audit must stay green on forward dates: they have no completed games.
   - Measure the new calls per run. Expect a few, not dozens.
   - Show one game whose `startDate` or line moved between the bulk load and now, by game id.

2. **dbt project and sources.**
   - Fill out `dbt/`: `dbt_project.yml`, a `profiles.yml` for key-pair auth (git-ignored; update `profiles.yml.example`),
     and `+query_tag` so every model and test carries the run tag.
   - Declare the 13 raw tables in `DAY1_GLUE."malex_cbb"` as sources. Add **freshness** on the game-level tables (DQ-07:
     warn after 30 h, error after 54 h) using `_loaded_at_utc`.
   - `dbt debug` and `dbt source freshness` must pass.

3. **Staging (FR-30, FR-31, FR-32).** One model per raw table that parses `record_json` into typed columns and keeps one row
   per natural key (latest `_loaded_at_utc`). At least:
   - `stg_games` with `tipoff_utc`, `local_tz`, `tipoff_local` and `game_date_local` from **one** macro using `game_tz`
     (US/Eastern) from config (FR-32);
   - `stg_team_game` from `games_teams`, with the nested `teamStats` / `opponentStats` flattened to columns;
   - `stg_player_game` from `games_players`, with the `players` list flattened, one row per player per game;
   - `stg_plays`, `stg_lines` (one row per game per sportsbook) and `stg_broadcasts`;
   - `stg_rankings`, `stg_teams`, `stg_player_season`, `stg_ratings_adjusted`, `stg_conferences`, and the conference history
     and play types.
   Keys are CBBD ids, never names. Document in the README how name changes, transfers, duplicate names and discontinued
   teams are handled (FR-31).

4. **Snapshots (FR-33 and R-020 finding 5).**
   - `dim_team` and `dim_player` from dbt snapshots: SCD2 with `valid_from` / `valid_to`, covering conference, name and
     position changes.
   - A snapshot of player season stats, so each day's season averages are kept and not overwritten. The standout rule
     (AG-02) compares a game with the season average **as of that game**.

5. **Facts (FR-34, FR-35, FR-38, FR-40).**
   - Build `fct_game` (scores, status, venue, local date, a consensus spread and total from `stg_lines`), `fct_team_game`,
     `fct_player_game` and `fct_plays`.
   - The large facts are incremental with `unique_key`, `incremental_strategy='merge'` and an `is_incremental()` window on
     `game_date` covering the look-back.
   - Cluster `fct_plays` by `season, game_date` and record `SYSTEM$CLUSTERING_INFORMATION` in the README.
   - A full refresh of an incremental fact must fail unless `--vars '{allow_full_refresh: true}'` is passed (FR-38). Watch
     it fail.
   - **FR-40 on the mart:** run
     `select count(*), count(distinct play_id), min(game_date), max(game_date) from <marts>.fct_plays`.
     Both counts must be over 1,000,000 and equal. Put the output in the README.

6. **The quality gate (DQ-01 to DQ-07, DQ-09).**
   - Implement the DQ table in REQUIREMENTS.md section 6: key `unique` / `not_null`; `relationships` from plays and stat
     lines to games and from games to teams; `accepted_values` on status, period (including OT, 2OT, 3OT+) and game type;
     exhibitions excluded from leaders and standouts.
   - Box-score sum (DQ-05): player points must equal team points, allowing a `TEAM` line. A mismatch **warns and logs the
     delta**, and quarantines only when nothing explains it.
   - Plausible scores and minutes (DQ-06).
   - **New test: a final game with no box score** (R-006 finding 2).
   - Unit tests on the z-score and box-score-sum logic (DQ-09).
   - Failing rows go to the quarantine schema with `store_failures`. `mart_validated_games` excludes every game with a
     quarantining failure and names the rule.
   - **Demonstration (required):**
     1. a green `dbt build`;
     2. one deliberately altered box score in a **scratch copy**, never the raw Iceberg tables, swapped in by a var;
     3. a rerun that shows the named failing test, the quarantined `game_id` and `rule_failed`, and that
        `mart_validated_games` excludes that game;
     4. restore and green again.

7. **dbt inside `cbb_daily` (OP-10, OP-22).**
   - Add a `dbt` TaskGroup after `publish` and before `record_run`: `dbt source freshness`, then `dbt build` (models,
     snapshots, tests). Its summary (models and tests passed, failed, warned; quarantined games) goes into the run-log
     summary.
   - A failed test fails the task only when it quarantines; warnings do not.
   - The DAG integrity test must still pass with the new tasks.
   - Run `airflow dags test cbb_daily <today>` in a throwaway home: green, one run-log row, dbt queries tagged in
     `QUERY_HISTORY`.
   - Then restart the :8081 instance if its environment changed, unpause, and show the next scheduled run time.

## Out of scope

Content marts (`mart_upcoming_games` and the rest, FR-36) and the agent: they come with R-010. Also out: the live poller,
news, and REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-007-report.md` with:
- each claim with its command and output;
- the schema names and why;
- the red test names for every new guard;
- the demonstration output from task 6;
- the FR-40 query result on `fct_plays`;
- the measured calls per daily run after R-028;
- when `cbb_daily` was paused and unpaused;
- findings, and anything not verified.

The last line is the measured clock line. Commit after each task with the ids. Include the staged register, CLAUDE.md,
`docs/pipeline_map.html` and this prompt if they are still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-007
# R-007 — dbt staging, snapshots, facts, quality gate and dbt in cbb_daily; upcoming games kept current (R-028)
```
