# cbb-main-R-030 — Content marts: what is worth posting this week

**Session:** `main` · **Requests:** R-030 (with R-031) · **Requirements:** FR-36, FR-37, AG-02, DQ-04
**Estimated run time:** 1.5–3 hours. **CBBD API calls: zero.** dbt only, on data already loaded.
Not a long live job.

Read `CLAUDE.md` first. Then read the R-007 report and REQUIREMENTS.md sections 5.4 and 5.6 (AG-01 to AG-04).

## Why this round

The agent (R-010) writes five weekly post series, and it may read only validated content marts (FR-36, AG-03). This round
builds those marts and the deterministic rules that pick the candidates (AG-02), so Marc can judge "what is worth posting"
on real output before any LLM is involved.

## Rules for this round

- **`cbb_daily` is unpaused**, and its `dbt_build` builds every model, these new ones included, at 00:00 UTC (4 PM
  Pacific). Leave the project green: a full `dbt build` plus `dbt test` passing before the round ends. If it cannot be green
  before 3:45 PM Pacific, pause `cbb_daily` and say so in the report.
- Every rule threshold lives once, in `include/cbb/config.yaml` under a new `content:` section, passed to dbt as vars.
  Extend `test_dbt_project_agrees_with_config_yaml` to cover these vars.
- **R-031 default, until Marc decides:** games against a non-Division I opponent are excluded from stat leaders and
  standouts. They still count on the schedule and in game totals. Make it a single config switch
  (`content.include_non_d1: false`).

## Tasks

1. **Content rules in config (AG-02).** Starting values, all in `content:`:
   - standout: `points_z >= 2.5` against the season average **as of that game** (from the R-007 snapshot logic), minutes
     ≥ 20, at least 3 prior games;
   - stat leaders: games played ≥ 60% of the team's games;
   - upcoming games: the next 7 days by `game_date_local`;
   - weekend slate: Friday to Sunday of the coming weekend in `game_tz`, top 10.

   Exhibitions are always excluded (DQ-04).

2. **The marts** in `dbt/models/content/`, reading only `mart_validated_games`, the validated facts and the dims. One row
   per candidate, with the columns the agent will cite (ids, names, the numbers, the date). For each mart, state the grain
   in its yml and test it `unique`.
   - **`mart_upcoming_games`.** Next 7 days. Teams, current AP and Coaches ranks, adjusted net ratings, consensus spread
     and total with the number of books, TV, `tipoff_local`.
     - It also carries a documented `matchup_score` that ranks how watchable a game is: both teams strong, a close
       spread, ranked teams.
     - The formula's weights live in config. Keep the formula simple enough to explain in one sentence.
   - **`mart_weekend_slate`.** The coming Friday to Sunday from `mart_upcoming_games`, top N by `matchup_score`, with
     where to watch.
   - **`mart_stat_leaders`.** Season-to-date per-game leaders for points, rebounds, assists, three-pointers made and true
     shooting (with a minimum-attempts rule in config). It also carries rank, games and team.
   - **`mart_standout_games`.**
     - Player games in the last 7 days that pass the standout rule, with the season average and z behind each one.
     - Plus **team upsets**: the consensus underdog won, with the spread and the final score.
   - **`mart_ranking_movers`** (FR-37). Week-over-week moves in the AP and Coaches polls, using an explicit
     `ranking_week_start` calendar, the poll provider and the poll date. Include teams entering and leaving the poll.
     Test it on a holiday week where the polls publish on different days, if the data has one. If not, say so.

3. **Lineage guard (FR-36 acceptance).** A pytest that reads `dbt/target/manifest.json` and fails if any model in
   `content/` depends, directly or upstream through any path, on a fact that has not passed through `mart_validated_games`.
   Name the allowed parents explicitly. Watch it fail by making one content mart read `fct_player_game` directly, then
   restore.

4. **Show the real output.** In the report, give the top rows of each mart as they stand today: 10 rows each, 5 for
   movers. These are what Marc will judge. For two standouts and one upset, show the numbers behind them (the season
   average, the z, the spread) so the rule can be checked by hand.

5. **Green and done.** Run a full `dbt build` and `dbt test` and report the counts. Then run `pytest -q`. Check that the
   next scheduled `cbb_daily` run will build the new models: they are in the project and there are no import or compile
   errors. No `airflow dags test` is needed, so no API calls.

## Out of scope

The agent and any LLM call (R-010), the MCP decision (D5), the live poller, news, and REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-030-report.md`. Include:
- the `content:` config with its values;
- the `matchup_score` formula in one sentence;
- each mart's grain and row count;
- the real top rows from task 4, and the hand-check numbers;
- the red test name from task 3;
- the `dbt build` and `dbt test` counts;
- findings: anything that looks wrong in the output, said plainly;
- whether `cbb_daily` was paused at any point.

The last line is the measured clock line. Commit with the ids, including the staged register, REQUIREMENTS.md and this
prompt if they are still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-030
# R-030 — content marts (upcoming, slate, leaders, standouts, movers) from validated data, rules in config, lineage guard
```
