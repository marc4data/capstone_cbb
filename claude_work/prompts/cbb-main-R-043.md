# cbb-main-R-043 — Run cbb_daily after the day's games are over: 12:00 UTC (4 AM Pacific)

**Session:** `main` · **Request:** R-043 · **Requirements:** FR-05, OP-10, AG-01
**Estimated run time:** 10–20 minutes (config, DAG and docs, by the measured history). **CBBD API calls: zero.**
Run after R-010 has closed: it touches `cbb_weekly_agent`'s schedule, which R-010 creates.

Read `CLAUDE.md` first.

## Why

Marc, 2026-12-14: "The timing of the cbb_daily makes no sense. … midnight UTC … that's between 4-7PM in the mainland US.
Most of the games are queueing up, or midstream. Our daily ETL should run after every game for the day is complete.
Something like 4AM PST would even have Hawaii games complete."

`@daily` fires at 00:00 UTC, which is 4 PM Pacific and 7 PM Eastern: the middle of the evening's games. The look-back
reloads those games a day later, so no data is lost. But every run lands half-finished games, and the posts that cite last
night's results wait a whole extra day.

## Tasks

1. **Prove the time from the data.**
   - From `fct_game`, find the latest tip-off time of day in UTC across the loaded seasons, Hawaii and other late West
     Coast games included. Add a generous game length, 2.5 hours.
   - Show that 12:00 UTC is after every one of them, by how much, and how many games, if any, would still be running.
     Report the five latest tip-offs.

2. **The schedule.**
   - Set `cbb_daily` to the cron `0 12 * * *` in UTC, with the expression stored in `config.yaml` (`daily.schedule_cron`)
     and read by the DAG. 12:00 UTC is 4 AM Pacific in winter and 5 AM in summer.
   - The OP-10 rule is that every schedule is in UTC, so do not add a Pacific time zone.
   - State the run-date semantics with the new time. The run at 12:00 UTC on 12-15 has `ds` 12-15; with the 3-day
     look-back it loads 12-12 to 12-15 plus 7 days forward. Last US evening's games (UTC 12-15, 00:00 to 08:00) are final
     by then.
   - Add a DAG integrity assertion that `cbb_daily`'s schedule equals the config value.

3. **The agent's schedule follows the data** (R-010 created `cbb_weekly_agent`). Re-check each series against the new
   daily time:
   - **Standouts and upsets:** after the daily run that brings last night's finals.
   - **Ranking movers:** the AP poll usually publishes on Monday, during the US day, after the Monday 12:00 UTC run. Find
     the publish time in the data (`pollDate` against when a new poll first appeared in `raw_rankings` by
     `_loaded_at_utc`), and schedule movers after the first daily run that can have it, likely Tuesday.
   - **Weekend slate:** lines arrive about a day before tip-off (R-042). Schedule the slate after the **Saturday 12:00 UTC**
     run, when Saturday's lines exist, unless the data shows Friday's run already carries them. Say which, and why.
   - **Stat leaders and upcoming games:** after a daily run.

   Prefer starting the agent tasks when `cbb_daily` succeeds (an Airflow Asset or an equivalent dependency) over a fixed
   later time, if the installed Airflow supports it cleanly. Say which you chose. `cbb_weekly_agent` stays paused.

4. **The instance picks it up, and lists each DAG once.** R-010 finding 8: `airflow dags list` on the running instance
   showed `cbb_daily` twice. Find out why. Possible causes include a stale serialized DAG, a second bundle or folder,
   or a copy of the file. Fix the cause, and show the list with each DAG exactly once.
   R-010 set `cbb_weekly_agent` to `0 2 * * 1,2,3,4,6`, two hours after the old 00:00 UTC daily run; task 3 replaces
   that.
   - `cbb_daily` stays unpaused. Show that the :8081 instance reads the new schedule (the next run time in UTC and
     Pacific) and that the DAG has no import errors.
   - If the instance needs a restart to read changed config, restart it the documented way.

5. **Docs.** Update the README, the CLAUDE.md known-trap line on `ds` (it names the 00:00 UTC run),
   `docs/pipeline_map.html` (the stats bar, the Daily run tab, the plan step) and the DAG's `doc_md`.

6. **Green.** `pytest -q`, with the DAG integrity test included.

## Out of scope

Data changes, dbt, the agent's logic, and REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-043-report.md` with:
- the latest tip-offs and the margin;
- the new schedule and the next run time;
- the agent series schedule with the reason for each;
- the poll publish-time finding;
- the red test name;
- the docs changed;
- findings.

The last line is the measured clock line. Commit with the ids.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-043
# R-043 — cbb_daily at 12:00 UTC (4 AM Pacific) after the night's games; agent series scheduled after the data they cite
```
