# cbb-main-R-052 — Put the posts on the basketball week: weekly series after Saturday, movers after the poll, a daily digest, Saturday hourly

**Session:** `main` · **Requests:** R-052, R-053, R-054, R-055 · **Requirements:** AG-01, AG-03, AG-05, OP-10, OP-12, FR-05
**Estimated run time:** 50–90 minutes (three schedules, two new series, one new DAG; by the measured history).
**CBBD API calls:** the Monday rankings load is about 1 call; each Saturday hourly run about 1 to 2. Building and testing
should need only a handful; say how many you used.
**Claude API:** the final step queues a full set of posts (about 50,000 tokens, as on 2026-12-17).

Read `CLAUDE.md` first.

## Why (Marc, 2026-12-20, from `notebooks/explore_marts__season.ipynb` cells 14 to 18)

> Looks like everything runs in a weekly cycle with Saturday being the culmination of the week, with more than 2X the
> games than any other day of the week. We need all the previously prescribed weekly articles to come after Saturday and
> then another weekly article to come out after the weekly rankings come out. Then a short daily digest on what happened
> yesterday. Most days of the week, with Saturday as the exception, games start densely in the 4PM Pacific hour. Sunday
> is 11AM Pacific. Saturday is all day long. We should shift to hourly updates for Saturday. Daily for the rest of the
> week is sufficient. The hourly should not call the weekly output. The assets to run the downstream weekly Airflow asset
> should only happen after a full Saturday slate.

Marc's answers to Cowork's questions: the Saturday hourly job is a **post from light data** (not a full load and dbt
each hour); the **slate runs Friday**; **movers runs Monday afternoon** after the poll lands, from an added rankings load.

## Target schedule (days are Pacific game dates; the current `series_days_utc` is UTC weekdays and goes away)

| Series | When | Started by | Covers |
|---|---|---|---|
| `upcoming`, `standouts`, `leaders` | Sunday, after the 4 AM daily load | new asset `cbb_week_loaded` | the game week that ended with Saturday |
| `slate` | Friday, after the 4 AM daily load | `cbb_daily_loaded` | Friday to Sunday ahead |
| `movers` | Monday afternoon, after the new poll is loaded | new asset `cbb_rankings_loaded` | the new AP and Coaches polls |
| `digest` (new, R-053) | every day, after the 4 AM daily load | `cbb_daily_loaded` | yesterday (Pacific) |
| `saturday_live` (new, R-054) | hourly on Saturdays, first tip to last final | its own schedule, never an asset | Saturday so far |

## Tasks

1. **The week-complete asset (R-052).** `cbb_daily` keeps updating `cbb_daily_loaded` on every successful run. It also
   updates a new asset, `cbb_week_loaded`, **only** on the run whose load contains Saturday's last final (the Sunday
   12:00 UTC run). Put the condition in one place (a small task with that outlet that skips on other days, or the
   cleanest Airflow 3.1.5 way you find). Prove with a test, and with the metadata DB, that a skipped day emits **no**
   event and the Sunday run does. Check with the data that the Sunday run really holds every Saturday final (late West
   Coast and Hawaii games); if not, say what time would.

2. **Agent DAGs by trigger.** Replace the one weekday-gated `cbb_weekly_agent` with DAGs (or one DAG per trigger) that
   start the series in the table above. Config replaces `series_days_utc` with a per-series `trigger` and, where needed,
   `day` (Pacific). A Clear of `cbb_daily` on a weekday must not start the Sunday series. Keep the failure callback from
   R-047 on every new DAG.

3. **Monday rankings load (R-055).** A small DAG on Monday afternoon Pacific (pick the time from when CBBD actually shows
   the new poll; look at `rankings` load times in the raw data or the API's poll dates) that reloads only `rankings`
   through write-audit-publish, rebuilds only the dbt models that depend on rankings, and updates `cbb_rankings_loaded`
   **only if a new poll week arrived**. If the poll is not there yet, retry on a bounded schedule, then end without the
   asset and log why. Holiday weeks with no poll (R-038 `dim_ranking_calendar`) end quietly, no alert.

4. **Daily digest series (R-053).** A short post on yesterday (Pacific): notable finals by `matchup_score`, upsets,
   standout individual games, from validated marts only (a new content mart, same rules as the others: content marts
   read validated marts, dimensions and reference staging only; `tests/test_content_lineage.py` must pass). One graphic
   from mart rows, as the other series do. Keep the content simple; Marc will shape it in the next round.

5. **Saturday hourly post (R-054), light data.** A DAG hourly on Saturdays (timezone `America/Los_Angeles`, from the
   hour before the first tip to the hour after the last expected final). Each run: one or two CBBD calls for Saturday's
   games and scores, stored in an ops table (no Iceberg, no dbt), then the agent drafts "Saturday so far" (finals since
   the last post, upsets, close games in progress) through the MCP server like every other series. It **never** updates
   `cbb_daily_loaded` or `cbb_week_loaded`. The gate for this series checks the snapshot's age, not the daily run.
   R-008's live scoreboard schema is still unobserved: probe the endpoint during today's or a fixture's live games and
   record what you learn; if no live game is available, build on the `games` endpoint for the date and say so.

6. **One post per series per period.** `content_hash` today uses the ISO week of the posting time
   (`include/cbb/mcp/service.py` about line 103), so a Sunday post would collide with Monday's posts of the same ISO
   week. Key each series by the period it covers: weekly series by the game week (the Saturday it ends with), `slate` by
   its Friday, `movers` by the poll week, `digest` by its date, `saturday_live` by date and hour. Rejected posts still
   free their slot (AG-05).

7. **Docs.** README schedule table, the DAG docs, `pipeline_map.html` if it lists DAGs or assets. Do not edit
   `REQUIREMENTS.md`; Cowork updates AG-01 from your report.

8. **The first full set.** When everything is green, start the week's series by hand for the game week that ended
   Saturday 2026-12-19 (upcoming, standouts, leaders), plus `digest` for 2026-12-19, so Marc has a full set to review.
   Earlier posts this ISO week are under the old key and stay in the queue for Marc to reject. Report each outcome.

9. **Green.** `pytest -q`, the DAG integrity test, and a staged break per new guard: a weekday Clear that must not start
   the Sunday series; a Monday run with no new poll that must not start movers; an hourly run that must not touch the
   daily or weekly assets. Name the test that went red for each.

## Safety

Airflow runs from this folder, so the 12:00 UTC `cbb_daily` run uses whatever is on disk. Keep `cbb_daily` importable and
green at every commit, and don't leave it mid-edit between 11:45 and 12:15 UTC. Leave new DAGs paused until their tests
pass, then unpause them and say so.

## Out of scope

Post wording and graphics polish (next round, with Marc), news (R-009), the full adaptive live poller (R-008 beyond the
probe), REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-052-report.md`: the new schedule as built (DAG, trigger, time in Pacific and UTC),
the asset events seen in the metadata DB, the poll timing evidence, the new marts and series, the content_hash keys, the
red tests, API calls and tokens used, the first full set's outcomes, and findings, including anything this prompt got
wrong. The last line is the measured clock line. Commit with the ids, including anything Cowork staged.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-052
# R-052 — weekly series after Saturday, movers after the poll, daily digest, Saturday hourly posts
```
