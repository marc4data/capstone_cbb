# cbb-main-R-033 — dbt naming: follow the dbt Labs convention, and make the lineage visible

**Session:** `main` · **Request:** R-033 · **Requirements:** FR-30, NFR-02
**Estimated run time:** 45–90 minutes. **CBBD API calls: zero.** Not a long live job.
**Order-independent with R-030**, but never at the same time: both change the dbt project. If R-030's content marts
already exist, rename their refs too; if not, R-030 will be written against the new names.

Read `CLAUDE.md` first.

## Why this round

Marc, 2026-12-14: "There's a standard practice to have models … use `<source>__<tablename>` so that there is visibility to
what's building the downstream models. We aren't using that naming convention."

dbt Labs' guide ("How we structure our dbt projects" and "How we style our dbt projects") names staging models
`stg_[source]__[entity]s`: a double underscore between the source system and the entity, entities plural, one staging
model per source table, and staging folders split by source system. Today the source is named `raw`, and the models are
`stg_games`, `stg_team_game` and so on.

## Tasks

1. **Baseline.** Record `git log -1 --format=%h`, `git status --short`, `pytest -q`, and the `dbt build` + `dbt test`
   counts. Record every object in the staging and marts schemas (`show views` / `show tables`), so the clean-up in task 5
   can be checked against this list.

2. **Rename to the convention.**
   - **Source.** Rename the dbt source `raw` to `cbbd`, the source system. Move staging into `models/staging/cbbd/` with
     `_cbbd__sources.yml` and `_cbbd__models.yml`.
   - **Staging.** Use `stg_cbbd__<entity plural>`. The proposed names are below; keep them unless a name reads wrong, and
     say why if you change one.

     | Today | New |
     |---|---|
     | `stg_games` | `stg_cbbd__games` |
     | `stg_team_game` | `stg_cbbd__team_games` |
     | `stg_player_game` | `stg_cbbd__player_games` |
     | `stg_plays` | `stg_cbbd__plays` |
     | `stg_lines` | `stg_cbbd__lines` |
     | `stg_broadcasts` | `stg_cbbd__broadcasts` |
     | `stg_rankings` | `stg_cbbd__rankings` |
     | `stg_teams` | `stg_cbbd__teams` |
     | `stg_player_season` | `stg_cbbd__player_seasons` |
     | `stg_ratings_adjusted` | `stg_cbbd__adjusted_ratings` |
     | `stg_conferences` | `stg_cbbd__conferences` |
     | `stg_conference_teams` | `stg_cbbd__conference_teams` |
     | `stg_play_types` | `stg_cbbd__play_types` |

   - **Intermediate.** Use `int_[entity]s_[verb]s` per the guide, for example `int_player_games_z_scored` and
     `int_box_score_deltas`.
   - **Marts.** Keep `fct_` / `dim_`, and `mart_` for content and validated marts. Document that choice in the README.
   - **Snapshots: do not rename `snap_team`, `snap_player` or `snap_player_season`.** A new snapshot name starts an empty
     history. Change only the refs they select from, then show each snapshot's row count before and after.

3. **Update every reference.** That covers `ref()`s, yml, data tests, unit tests (`_unit.yml`), `macros/dq_rules.sql`, the
   R-030 content marts, pytest files that name models, `include/cbb/dbt_run.py` if it names any, the README,
   `docs/pipeline_map.html` (the dbt boxes and the R-007 names) and `notebooks/explore_raw.ipynb` if it names any.
   `grep -rn "stg_\(games\|team_game\|player_game\|plays\|lines\)\b"` and similar must come back empty outside the report
   and git history.

4. **Build and prove nothing changed but the names.**
   - `dbt build` and `dbt test` must be green with the same test counts as the baseline. Any difference is a finding.
   - Row counts of every staging model, fact and mart must be equal before and after: show the pairs.
   - FR-40 on `fct_plays` must give the same result.

5. **Clean up the old objects.** The renamed models leave their old views and tables behind in the `BOOTCAMP` dbt schemas.
   - List the orphans by comparing the schemas with `dbt ls`, then drop only those orphans.
   - Never touch `DAY1_GLUE`, the ops schema or the snapshot tables.
   - Show the list you dropped.

6. **Lineage you can see.** `dbt docs generate` must succeed. Add to the README how to open the lineage graph locally, on
   a port that does not clash with Airflow's 8081 (for example `dbt docs serve --port 8082`). Also add how to show one
   model's upstream and downstream from the command line (`dbt ls --select +fct_plays+`). Put the output of that command
   in the report.

7. **The daily run still works.** `cbb_daily` is unpaused and runs `dbt build` at 00:00 UTC (4 PM Pacific). Either finish
   green before 3:45 PM Pacific, or pause it first and unpause when green. Report which.
   - Run `airflow dags test cbb_daily <today>` only if a DAG or `dbt_run.py` file changed. It costs about 13 API calls;
     otherwise skip it.

## Out of scope

Any logic change. This round renames, cleans up and documents, and nothing else.

## Report

Write `claude_work/reports/cbb-main-R-033-report.md`. Include:
- the final name map;
- the before and after counts (tests, rows, FR-40);
- the snapshot counts;
- the dropped orphans;
- the lineage command output;
- whether `cbb_daily` was paused;
- findings.

The last line is the measured clock line. Commit with the ids, including the staged register and this prompt if they are
still uncommitted.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-033
# R-033 — dbt names follow stg_cbbd__<entities>, orphans dropped, lineage documented; nothing else changed
```
