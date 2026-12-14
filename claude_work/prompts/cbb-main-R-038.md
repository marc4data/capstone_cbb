# cbb-main-R-038 — Freshness on every daily table; standouts, matchup score and leader ties fixed

**Session:** `main` · **Requests:** R-038, R-035, R-039, R-040 · **Requirements:** DQ-07, AG-02, FR-36
**Estimated run time:** 10–25 minutes (dbt and config only, by the measured history in CLAUDE.md). **CBBD API calls: zero.**
Not a long live job.

Read `CLAUDE.md` first. Then read the R-030 report, especially findings 1 to 3.

## Rules

- `cbb_daily` is unpaused and builds every model at 00:00 UTC (4 PM Pacific). Finish green before 3:45 PM Pacific, or pause
  it first and unpause it when green. Report which.
- Every threshold lives in `config.yaml`, passed to dbt as vars. `test_dbt_project_agrees_with_config_yaml` must cover
  each new value.
- Watch every new or changed guard fail by name, then restore it.

## Tasks

1. **R-038: freshness on every table the daily run loads.**
   - R-007 set `freshness: null` on `rankings`, `teams`, `stats_player_season` and `ratings_adjusted`. Since R-026, all
     four are reloaded by every daily run, so give them the same thresholds as the game-level tables: warn after 30 h,
     error after 54 h, on `_loaded_at_utc`.
   - Leave `conferences`, `conferences_history` and `plays_types` without freshness. They were loaded once and are not
     in the daily run. Say so in a yml comment.
   - **Poll staleness, a separate check.** `_loaded_at_utc` on rankings is fresh every day even when no new poll has
     published. Add a data test with severity `warn`: during the season, the latest AP poll date is no older than
     `content.max_poll_age_days` (default 9). It is a warning, because polls skip weeks around the holidays (R-030 found
     a 14-day gap). Show its result today.
   - Extend `test_every_raw_dataset_is_a_dbt_source_and_game_level_ones_have_freshness`. It must now require freshness
     on every dataset in the daily config and none on the three reference tables. Break it by removing one table's
     freshness, and name the red test.
   - `dbt source freshness` must pass on all 10 daily tables.

2. **R-035: standouts are worth posting.** Starting rule, Cowork's lean, which Marc may change before or during the
   round:
   - `points >= 20` **and** `points_z >= 2.5`, against at least **5** earlier games;
   - minutes ≥ 20, as today;
   - at most 10 player standouts per week, ranked by z.

   Put every value in `content.standout`. Upsets stay as they are. Show the new top 10 next to the old one: who left,
   who stayed. Keyshawn Hall (40 against 18.09) and Makhai Valentine (30 against 6.56) should stay; Bradley Floyd (14)
   should go. Say so if they don't.

3. **R-039: the matchup score is fair to games without a line.** Today a missing line gives closeness 0, so the 11 games
   with a line float to the top: unranked Arizona State @ Oregon State is #2 of 300.
   - When `n_books = 0`, score on strength and ranked only, with their weights rescaled to sum to 1.
   - Add a `has_line` column, so a post can say "no line yet".
   - Add a unit test with two otherwise-equal games, one with a pick'em line and one with none: the pick'em game must
     not lose because of the missing line. Watch it fail on the old formula.
   - Show the new top 10 and the weekend slate.

4. **R-040: ties share a rank.** Use `rank()`, not `row_number()`, in `mart_stat_leaders`, so tied values share a rank.
   The mart's grain test must still hold (category × athlete). Show the threes-made tie (Georgia State and NC State,
   4.091) with both players at the same rank.

5. **Green.**
   - Run `dbt build` and `dbt test` and report the counts.
   - Run `pytest -q`.
   - The lineage guard (`tests/test_content_lineage.py`) must still pass.

## Out of scope

R-031 (non-Division I games stay out, unchanged), R-037 (schema ownership), the agent, and REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-038-report.md`. Include:
- the new config values;
- the freshness results for all 10 tables;
- the poll-staleness result;
- the standouts before and after;
- the new upcoming top 10 and slate;
- the leader tie;
- the red test names;
- the counts;
- whether `cbb_daily` was paused;
- findings.

The last line is the measured clock line. Commit with the ids, including the staged register and this prompt if they are
still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-038
# R-038 — freshness on all daily tables + poll staleness, standouts tightened, matchup score fair without lines, leader ties
```
