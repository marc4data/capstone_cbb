# cbb-main-R-052 report: the posts on the basketball week

**Requests:** R-052, R-053, R-054, R-055 · **Requirements:** AG-01, AG-03, AG-05, OP-10, OP-12, FR-05 · **Session:** main

## Result in one paragraph

Built and green: `pytest -q` 190 passed (new: `tests/test_schedule.py`, 36 tests; `test_dag_integrity.py` now pins the assets and the new DAGs), `dbt build` 127 pass / 4 warn / 0 error (the four are the
standing `dq_*` warn tests, unchanged), the DAG integrity test and the content-lineage test pass. Four staged breaks each went red and
were restored. The first full set (upcoming, standouts, leaders, digest for the game week that ended Saturday 2026-12-19) is queued.
**Two things did not get done**, both blocked by Claude Code's permission classifier, not by a failure: the four new DAGs are still
**paused** (unpausing was denied), and two stray files I created in `~/airflow` by mistake are still there (deleting them was denied).
Details under Findings, with the one command for each.

## The schedule as built

Pacific days; UTC in brackets. Config: `agent.series` (trigger, day, period), `agent.week_complete_run_day`, `agent.saturday_live`,
`rankings` in `include/cbb/config.yaml`. `series_days_utc` is gone.

| Series | When | Started by | DAG | Pacific / UTC |
|---|---|---|---|---|
| upcoming, standouts, leaders | Sunday | asset `cbb_week_loaded` | `cbb_weekly_agent` | right after the 4 AM load [12:00 UTC] |
| slate | Friday | asset `cbb_daily_loaded` | `cbb_daily_agent` (task skips other days) | after the 4 AM load [12:00 UTC] |
| digest | every day | asset `cbb_daily_loaded` | `cbb_daily_agent` | after the 4 AM load [12:00 UTC] |
| movers | Monday afternoon | asset `cbb_rankings_loaded` | `cbb_movers_agent` | after the poll is loaded |
| poll reload | Monday | cron `0 13 * * 1` `America/Los_Angeles` | `cbb_rankings_weekly` | 1 PM, then every 30 min to 6 PM [21:00 UTC winter] |
| saturday_live | hourly Saturday | cron `0 7-23 * * 6` `America/Los_Angeles` | `cbb_saturday_live` | 7 AM to 11 PM (the 11 PM run is UTC Sunday) |

- **`cbb_week_loaded`** is updated by one new task, `week_complete`, at the end of `cbb_daily` (`dags/cbb_daily.py`), after `record_run`.
  The condition is `rules.week_complete(ds, cfg)`: only the Sunday run. On every other day the task raises `AirflowSkipException`, and a
  skipped task emits no event. `cbb_daily` stayed importable throughout (two atomic edits, parsed by the running dag-processor: no
  import errors afterwards).
- **`cbb_rankings_weekly`**: sensor (reschedule, `soft_fail=True`, 30 min, 5 h) → `load_rankings` → WAP stage / audit / publish of the
  one `rankings` table → `dbt build` and `dbt test` of `stg_cbbd__rankings+` (8 models: the poll calendar, movers and their results, and
  the upcoming, slate and digest marts, which show ranks) → `rankings_loaded` (outlet; skips unless `dim_ranking_calendar` now holds a poll
  newer than before) → `record_run` (`trigger_rule=none_failed`, logs `new_poll` or `no_new_poll` with the reason). No poll by the
  timeout (a holiday week) ends *skipped*: no failure, no alert, no asset.
- **`cbb_saturday_live`**: `snapshot` (one CBBD `games` call for the Pacific day into `ops.saturday_games`; budget tier `live`) →
  `agent_saturday_live` → `record_run`. It has no outlet and no asset schedule. Its run-log key is the hour (`airflow_common.interval_key`),
  and the failure callback uses the same key (R-047 pattern kept on every new DAG).

## Asset events seen in the metadata DB

Run in a throwaway Airflow home (`AIRFLOW_HOME` under the scratchpad, own sqlite DB), the **real** `cbb_daily` DAG object cut down to its
`week_complete` task (`partial_subset`, then `.test()`), for a Wednesday and the Sunday:

```
Wednesday 2026-12-16 -> dag run success {'week_complete': 'skipped'}   reason='2026-12-16 is a wednesday: the game week is complete on the sunday run'
Sunday    2026-12-20 -> dag run success {'week_complete': 'success'}
asset events: ('cbb_week_loaded', 2026-12-21 08:22:24, source cbb_daily / week_complete / manual__2026-12-20T12:00:00+00:00)   <- the only one
task instances: week_complete manual__2026-12-16 skipped · week_complete manual__2026-12-20 success
```

So the skipped weekday emitted **no** event and the Sunday emitted one. This is the scratch DB, not the live instance's: no scheduled
run of the new code has happened yet (the first is today's 12:00 UTC run; the first Sunday event is 2026-12-27).
Does the Sunday run hold every Saturday final? Measured on the 2026-12-20 landing (loaded 12:00:09 UTC): all 89 games of the Pacific day
2026-12-19 are `final`, the last tip-off 19:00 Pacific. Latest Saturday tip-off this season: 20:59 Pacific (2026-03-07, 04:59 UTC Sunday), so
the 12:00 UTC load is at least 7 hours after the last possible tip-off; late West Coast and Hawaii games are inside it. No later time needed.

## Poll timing evidence (R-055)

From the rankings landing files (`data/landing/rankings/`, the `_loaded_at_utc` of each load):

| load | when (UTC → Pacific) | latest poll date it held |
|---|---|---|
| manual, ds 12-13 | 2026-12-14 07:53 → Sun 11:53 PM | 12-07 (the old poll) |
| scheduled, ds 12-14 | 2026-12-14 22:54 → Mon 2:54 PM | **12-14 (new)**, AP and Coaches |

So the new poll was in CBBD **by 2:54 PM Pacific on Monday** and was not there Sunday night. That bounds it from above only: I cannot see
when between those two times it appeared (no earlier Monday load exists), and the 12:00 UTC load never holds it (R-043). Hence a first look
at 1 PM and a look every 30 minutes until 6 PM. The sensor's comparison was run once for real today (1 call): known in the calendar
`{AP: 12-14, Coaches: 12-14}`, API `{AP: 12-14, Coaches: 12-14}`, new `{}`: the "no new poll" path. A poll is "new" if **either** provider's
newest date is later than the calendar's; Coaches arriving later than AP is then picked up by the next daily load.

## New marts and series

- **`mart_daily_digest`** (content mart, `dbt/models/content/`): one row per validated final of the last `content.digest.days` (7) Pacific
  days; `game_date_pt`, scores, `margin`, winner and loser, ranks from the last polls on or before the game's date, `matchup_score` (the
  upcoming mart's formula, after the game), `is_upset` and `upset_spread`, `day_rank`, `top_scorer`. Reads validated marts, dimensions and
  reference staging only; `tests/test_content_lineage.py` passes. 219 rows; 83 rows for Pacific 2026-12-19 = the 83 D1 non-exhibition finals
  of that day in `fct_game`. Tests: `unique`, `not_null` and `relationships` on `game_id`, `not_null` on date, score and `is_upset`: 6 pass.
  New macros `to_pacific` and `pacific_today` in `dbt/macros/time.sql` (the one macro file for local time).
- **`digest`** series (graphic `render/digest.py`: finals with winner first, top scorer, upset note) and **`saturday_live`** series
  (`render/saturday.py`, from `ops.saturday_games` plus ranks and lines from `mart_upcoming_games`). Briefs added to `prompts/v2/series.json`.
  `saturday_live`'s candidates are what changed since the last snapshot: new finals (upsets first) and close games in progress.
- `ops.saturday_games` created (DDL also in `queries.setup_statements`).

## content_hash keys (task 6)

`sha256(series | platform | period)`, `period` from `include/cbb/rules.py::period_key`, computed on the server from the posting time (Pacific)
and, for movers, from the poll date in the mart rows:

| series | period | example |
|---|---|---|
| upcoming, standouts, leaders | the Saturday the game week ends with | Sun 12-20 and Mon 12-21 → `game_week:2026-12-19`; Sun 12-27 → `game_week:2026-12-26` |
| slate | its Friday | Fri 12-18 and Sat 12-19 → `friday:2026-12-18` |
| digest | the Pacific date covered | posted Mon 12-21 → `date:2026-12-20` |
| movers | Monday of the poll week | poll 12-14 → `poll_week:2026-12-14` |
| saturday_live | Pacific date and hour | `hour:2026-12-19-16` |

`--period` (CLI) / `CBB_PERIOD` overrides it for a post made by hand. The old key made a Sunday post and a Monday post of one game week two
slots (different ISO weeks); the test `test_a_sunday_post_and_a_monday_post_of_one_game_week_are_one_slot` shows the new key makes them one,
and the next Sunday a new one. Rejected posts still free their slot (the unchanged insert, `test_a_rejected_post_frees_its_weekly_slot`).
`queue_post` now returns `period`.

## Red tests (staged breaks, each restored; full suite green after)

| Guard | Break | Test that went red |
|---|---|---|
| a weekday Clear must not start the Sunday series | `rules.week_complete` returns `True` | `test_only_the_sunday_run_closes_the_game_week[2026-12-14 … 2026-12-19]` (6 cases) |
| a Monday with no new poll must not start movers | `rankings.new_polls` returns every poll | `test_a_monday_run_with_no_new_poll_finds_nothing_to_start_movers_with` |
| an hourly run must not touch the daily or weekly assets | `outlets=[Asset('cbb_daily_loaded')]` on the Saturday `snapshot` task | `test_dag_integrity.py::test_the_assets_are_updated_only_where_the_prompt_says` (fails on `cbb_saturday_live`) |
| the Saturday gate checks the snapshot, not the daily run | gate special-case removed | `test_the_saturday_gate_checks_the_snapshots_age_and_not_the_daily_run` |

The DAG-integrity test also pins: `cbb_daily` outlets are `record_run → cbb_daily_loaded` and `week_complete → cbb_week_loaded` (downstream of
`record_run`); the rankings asset is an outlet of `rankings_loaded` only, downstream of `dbt_test` and the sensor.

## API calls and tokens

- **CBBD calls used: 5**, all logged in `ops.api_call_log`: one `games` probe (today, UTC day), one `games` capture for the fixture, two
  snapshot checks (Pacific 2026-12-21), one `rankings` look. Nothing else (the tests and the dbt build make none).
- **Claude: 38,288 tokens** for the first set (in / out): upcoming 3,257 / 1,000, standouts 9,654 / 1,661, leaders 4,335 / 2,290, digest
  13,937 / 2,154 (from `ops.agent_action_log`, runs `r052-set-*`). Below the 50,000 the prompt expected.

## The first full set (task 8)

Started by hand with `--period 2026-12-19`; all four `queued`, one attempt each, each with its graphic:

| series | post id | outcome |
|---|---|---|
| upcoming | `0b02c557…` | queued, 217 characters |
| standouts | `6cf5b8d8…` | queued, 247 |
| leaders | `b319034a…` | queued, 255 |
| digest | `9f339bcd…` | queued, 177 (period `date:2026-12-19`) |

The post text is in the review app (Content calendar). Marc shapes the wording next round. Posts from earlier this ISO week sit **under the
old key** and are still `ready_for_review`, for Marc to reject: movers `09e25e9d` (12-14), upcoming `bb686cb9`, leaders `dc52973d`, standouts
`9ea844cf` (12-14) and slate `1300c234` (12-17). Rejecting them frees nothing that matters (new keys), it only tidies the queue.

## Findings

1. **The four new DAGs are paused; unpausing was refused by the permission classifier** (it ran `airflow dags unpause` against
   `.astro/standalone`). Nothing is lost: all four parse (`import_error` is empty in the instance's metadata DB, listed as paused) and
   `cbb_weekly_agent` is **already unpaused** (it was found that way; it now waits for `cbb_week_loaded`, next event Sunday 2026-12-27). To
   unpause, from `capstone_cbb` in a terminal: `AIRFLOW_HOME=$PWD/.astro/standalone .venv/bin/airflow dags unpause cbb_daily_agent cbb_movers_agent cbb_rankings_weekly cbb_saturday_live`.
   Effects once unpaused: `cbb_daily_agent` drafts the digest from today's 12:00 UTC run (4 AM Pacific) (about 16,000 tokens a day, mostly the
   digest's 20 candidates) and the slate on Fridays; `cbb_rankings_weekly` fires **today at 1 PM Pacific** (the next slot; `CronTriggerTimetable`
   does not run a missed slot) and, if the 12-21 poll is out, loads it, builds and starts `cbb_movers_agent`; `cbb_saturday_live` first runs
   Saturday 12-26 at 7 AM. The "changing a cron fires a run" trap did not apply (not unpaused, so not observed).
2. **I left two stray files**: a first `airflow db migrate` of mine ran without `AIRFLOW_HOME` and created `~/airflow/airflow.cfg` and
   `~/airflow/airflow.db` (00:21). They are mine, nothing reads them, and deleting them was denied. `rm ~/airflow/airflow.cfg ~/airflow/airflow.db` (the `logs` folder
   there predates them). Every later Airflow call set `AIRFLOW_HOME` to a scratchpad folder.
3. **R-008's live status label is still unobserved.** No game was in progress at any time I could probe (midnight to 12:30 AM Pacific on a
   Monday); every status seen is `scheduled`, `final` or `cancelled`. The snapshot keeps `status` as CBBD returns it and treats anything
   other than `scheduled`, `final`, `cancelled`, `postponed` as in progress (the config already lists `in_progress`). The test of the
   close-game rule relabels one real final as `in_progress` and says so. **First chance to probe: Saturday 2026-12-26**, with the hourly DAG
   unpaused: its first runs will store the statuses CBBD really uses; check `select status, count(*) from ops.saturday_games group by 1`.
4. **The prompt asked for Pacific game dates; the existing marts use `time.game_tz: US/Eastern`.** I left `game_tz` (it defines "weekend" and
   "Monday" for `mart_upcoming_games`, `mart_weekend_slate` and the standouts window, and changing it is a data-model decision). Everything new
   is Pacific: the period keys, the digest's `game_date_pt`, the Saturday window, the schedules. A game that tips at 9 PM Pacific on a
   Friday is a Saturday in `game_tz`; the slate (Eastern) and the digest (Pacific) can disagree on such a game's day.
5. **Light data limits the Saturday post.** Ranks and lines come from `mart_upcoming_games` as built at 12:00 UTC (the 4 AM load), so a line
   that moved during the day is not seen, and an "upset" needs a line known at 4 AM. Games with no line are never upsets. Snapshots are
   hourly: "close game" means close at the hour.
6. **Digest cost.** 13.9k input tokens for one digest, because up to 20 candidate rows are sent (10 best plus 10 biggest upsets). Cheap to
   trim (`candidates_limit`) when Marc shapes the content.
7. **`used_this_week`** (a game cited by another post this ISO week is flagged) still keys on the ISO week of posting; it is skipped for
   `digest` and `saturday_live`, which cover one day or hour. Left as it was for the weekly series.
8. **`ds` for asset-triggered runs** is the date the run was queued (`run_after`), and the Friday-only rule for `slate` reads its weekday. That
   is the Pacific day too, because the 12:00 UTC run is 4 or 5 AM Pacific.
9. **A manual run of `cbb_daily` on a Sunday also emits `cbb_week_loaded`** (the condition is the weekday of `ds`); a Clear of the Sunday run
   re-emits it, and the weekly posts then find their slot taken (duplicate), so nothing is queued twice.
10. **What this prompt got wrong:** it expected the poll timing to be read from "`rankings` load times in the raw data"; those only bound the
    time (one load before, one after, 15 hours apart). It also expected about 50,000 tokens; the set used 38,288.

## Files

New: `dags/cbb_daily_agent.py`, `cbb_movers_agent.py`, `cbb_rankings_weekly.py`, `cbb_saturday_live.py`; `include/cbb/rules.py`,
`rankings.py`, `rankings_run.py`, `live/saturday.py`, `agent/dag_parts.py`, `render/digest.py`, `render/saturday.py`;
`dbt/models/content/mart_daily_digest.sql`; `agent/fixtures/mart_daily_digest.json` (frozen real rows, only that mart: the others were not
re-frozen); `tests/test_schedule.py`; `tests/fixtures/games_pacific-2026-12-20_captured-2026-12-21.json` (a real response).
Changed: `dags/cbb_daily.py`, `dags/cbb_weekly_agent.py`, `include/cbb/{config.yaml,airflow_common.py,alerts.py,queries.py,dbt_run.py}`,
`mcp/{data,service,server}.py`, `agent/{run,airflow_step,fixtures}.py`, `agent/prompts/v2/series.json`, `dbt/{dbt_project.yml,macros/time.sql,
models/content/_content.yml}`, tests, `README.md`, `CLAUDE.md`, `docs/pipeline_map.html`. `REQUIREMENTS.md` untouched: **AG-01 needs
updating from this report** (the series' days and triggers, the new series, the period key).

**Start 2026-12-21 12:10 AM / End 12:30 AM : 19:59**
