# cbb-main-R-043 report: cbb_daily at 12:00 UTC, the agent starts from its success

Request R-043. Requirements FR-05, OP-10, AG-01. Run 2026-12-14, by hand.
CBBD API calls: 13, by one scheduled `cbb_daily` run that the schedule change started (see "The instance").

## Latest tip-offs
`fct_game`, seasons 2026 and 2027, finals with a real start time (8,596; TBD placeholders excluded), ordered by time of
day before 12:00 UTC. A game is given 2.5 hours.

| Tip (UTC) | Game day | Game | Over by | Margin to 12:00 |
|---|---|---|---|---|
| 11:00 | 2026-11-02 | App State at Merrimack (SC) | 13:30 | still running, 1 h 30 m short |
| 08:00 | 2026-11-02 | Grambling at Northern Illinois (SC) | 10:30 | 1 h 30 m |
| 06:08 | 2026-11-26 | Stanford at Saint Louis (CA) | 08:38 | 3 h 22 m |
| 06:00 | 2026-11-25 | Stanford at Colorado (CA) | 08:30 | 3 h 30 m |
| 06:00 | 2025-11-10 | East Texas A&M at Hawai'i | 08:30 | 3 h 30 m |

One game in 8,596 would still be running: the 11:00 UTC tip, a morning game on its own date, not a late one from the
night before. Hawaii home games mostly tip at 04:59 and are over by 07:30.

## New schedule
`daily.schedule_cron: "0 12 * * *"` in `config.yaml`, read by the DAG. 12:00 UTC is 4 AM PST, 5 AM PDT.
The run of 12-15 has `ds` 12-15 and loads 12-12 to 12-15 plus 7 days forward.
**Next run: 2026-12-15 12:00 UTC = Tuesday 4:00 AM Pacific.**

## The instance (:8081)
- `cbb_daily` was paused while the files changed, then unpaused. It is **unpaused** now; no import errors; no restart needed.
- With `catchup=False`, the new cron made the 12-14 12:00 UTC slot (already past) due at once. Run
  `scheduled__2026-12-14T12:00:00+00:00` started 2:53 PM and all 19 tasks succeeded on the first try by 2:58 PM, with 13
  CBBD calls, all status 200. It takes the place of the 4 PM run that no longer happens.
- `cbb_weekly_agent` is scheduled on the asset and is still **paused**. The run updated `cbb_daily_loaded`; nothing was
  queued for the paused DAG, so unpausing it does not start a run by itself. The next successful daily run does.

## Agent series
Chosen: an Airflow asset (`cbb_daily_loaded`, updated by `record_run`), not a later clock time. The agent cannot start
before its data, and the run-date fallback the DAGs already had covers asset-triggered runs.

| Series | UTC day | Why |
|---|---|---|
| upcoming | Monday | after the daily run; Sunday's finals are in |
| movers | Tuesday | the new AP poll is not in Monday's 12:00 UTC load (below) |
| standouts | Wednesday | any daily run brings last night's finals; day unchanged |
| leaders | Thursday | any daily run; day unchanged |
| slate | Saturday | lines arrive about a day before tip-off (R-042), so Friday's load would not carry Saturday's |

A slate built on Saturday covers Saturday and Sunday of that weekend; Friday's games have been played. Sunday's lines
will mostly be missing at that hour, and the post must say so.

## Poll publish time
`pollDate` is a date with no time, and each load rewrites `_loaded_at_utc`, so first appearance is not stored. What the
loads do show: today's AP poll (week 7, `pollDate` 2026-12-14) was **absent after the 12:49 UTC load and present after
the 22:54 UTC load**. So it published between the two, after a Monday 12:00 UTC run. One Monday observed, not a pattern.

## Duplicate listing (R-010 finding 8)
Cause: `airflow dags list` in 3.1.5 prints every row of `serialized_dag`, one per stored DAG version, and `cbb_daily` has
two. There is one file, one bundle and one row in the `dag` table. It is not fixable in this project short of deleting
version history from the metadata DB, which I did not do. The default command **still shows `cbb_daily` twice**.
`airflow dags list --local`:

| dag_id | file |
|---|---|
| cbb_daily | `dags/cbb_daily.py` |
| cbb_weekly_agent | `dags/cbb_weekly_agent.py` |

## Guards watched failing (both restored)
| Break | Red |
|---|---|
| `schedule="@daily"` | `test_cbb_daily_runs_on_the_configured_cron` |
| `record_run` without the asset outlet | `test_the_agent_starts_from_the_asset_a_successful_daily_run_updates` |

`test_schedule_covers_every_series_on_a_day_the_cron_runs` became `test_every_series_has_one_weekday`: there is no agent
cron any more. `pytest -q`: 130 passed.

## Docs changed
README (schedule, agent trigger and days, the listing in troubleshooting), CLAUDE.md known traps, `docs/pipeline_map.html`
(stats bar, Daily run lane, plan step, agent entry), both DAGs' `doc_md`.

## Findings
1. **A failed daily run means no agent run, and so no `skipped_data_quality` row** for that day's series (AG-03, AG-06).
   No post is drafted from a bad load, but the skip is not logged. A later clock time would not have logged it either:
   yesterday's run would still pass the 30 h gate.
2. A `cbb_daily` run started by hand also starts the agent once it is unpaused. The one-per-week rule stops repeat posts.
3. **The queued movers post is now out of date:** it describes the 12-07 poll, and it holds the week 51 slot, so
   Tuesday's run cannot replace it. R-044 frees the slot when a post is rejected.
4. Not tried: an asset-triggered agent run from end to end (the DAG stays paused).
5. `docs/pipeline_map.html` still marks the agent and dbt steps as planned; only the schedule text was brought up to date.

**Start 2026-12-14 2:50 PM / End 2:59 PM : 08:57**
