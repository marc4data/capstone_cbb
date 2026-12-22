# cbb-main-R-057 — Approved posts go out to X: at their series' time, or within 10 minutes if late

**Session:** `main` · **Requests:** R-056, R-057 · **Requirements:** AG-05, AG-06, AG-09, OP-10, OP-12
**Run after:** `soc-main-R-011` (social_publisher's `publish-external`). If it is not committed, stop and say so.
**Estimated run time:** 35–60 minutes.
**X API:** none in this round; every call to social_publisher here is `dry_run`. The first live post is Marc's switch.

Read `CLAUDE.md` first, then `../social_publisher/README.md` for the `publish-external` manifest and statuses.

## Why (Marc, 2026-12-22)

> I approved a post that has nowhere to go. All the work to source the data, model it, put quality tests on it in dbt, then
> automate in airflow... but nothing to show the world for that effort and those skills.

Decided: the capstone never holds an X token. **social_publisher posts to @marc4data**; the capstone decides *when* and
hands it the approved post. Timing (Marc): **"A, plus post within 10 minutes if late"**: a post goes out at its series'
publish time, or within 10 minutes of approval if that time has passed. Which posts: **"Anything I approve."**

## Tasks

1. **Approval pins the text.** When Marc approves in the reviewer app (`include/cbb/review.py`), store
   `approved_at_utc` and `approved_text_sha256` (SHA-256 of the exact `post_text`) on the `ops.post_queue` row. Add the
   columns with `setup_statements` and a one-off `alter` for the live table (Cowork's R-047 lesson: `create table if not
   exists` does not add columns). Rows approved before this round (the 12-21 movers) get the hash of their current text and
   their review time from `agent_action_log`.

2. **Publish time per series** in config, Pacific (start values; Marc may change them): `digest` 08:00 daily, `upcoming`,
   `standouts`, `leaders` Sunday 09:00, `slate` Friday 09:00, `movers` 17:00 on the poll's Monday, `saturday_live` as soon as
   approved. Set `scheduled_for_utc` from it when a post is queued. Due = the later of `scheduled_for_utc` and
   `approved_at_utc`.

3. **`cbb_publish` DAG**, every 10 minutes. How to call social_publisher (from `soc-main-R-011`): `uv run --directory <soc repo> publish-external <manifest.json>`, one JSON line out, exit 0 published or dry_run, 1 refused or failed, 3 outcome_unknown. Airflow here is Astro standalone on Marc's Mac (no Docker), so the task can reach soc's `.env` and journal; put the absolute path of `uv` and of the soc repo in config, because Airflow's PATH may not include `~/.local/bin`. soc's off switch (`X_PUBLISH_ENABLED`) defaults to off and answers `refused`: treat that as "waiting", not a failure. It selects approved, unpublished posts that are due, oldest first, and calls
   `publish-external` once per post (a subprocess in social_publisher's environment, path from config), with
   `source: "cbb"`, `source_post_id`, the text, the hash, the image paths and `dry_run` from config. It records the result on
   the row (`publish_status`, `platform_post_id`, `platform_url`, `published_at_utc`, `publish_error`) and an
   `agent_action_log` row with the outcome (`published_to_x`, or the existing `published_to_sandbox` for a dry run).
   `refused` for the daily cap or the gap is not an error: the post waits for the next run. `outcome_unknown` stops that
   post from being sent again and alerts. The R-047 failure callback is on the DAG. It never touches any asset.

4. **The switch.** `publish.live: false` in config (default). While false, every call is `dry_run` and the row shows
   `dry_run` with what would have been sent. Marc flips it after reading a dry run; say exactly where in the README.

5. **Reviewer app.** Content calendar shows each post's publish status, its due time in Pacific, and for a published post a
   link to it on X. An approved post's text cannot be edited (the hash would no longer match).

6. **Tests and staged breaks.** Not approved → never sent; approved but not due → not sent; due → sent once, and a second
   run sends nothing; text changed after approval → social_publisher refuses on the hash, and the row says so; `live: false`
   → only dry runs. Name the red test for each break.

7. **Dry run for real.** With the DAG unpaused and `live: false`, let it pick up the approved 12-21 movers post. Show the row
   and the action log after one run, and the manifest that was sent (paths, hash, no token anywhere).

8. **Docs and requirements.** README (the publish flow and the switch), `pipeline_map.html`. Do not edit
   `REQUIREMENTS.md`: Cowork changes the out-of-scope line and AG-06 from your report.

## Out of scope

Post wording and graphics (the content round with Marc), LinkedIn, any live post.

## Report

`claude_work/reports/cbb-main-R-057-report.md`: the columns added, the publish times, the DAG and its first dry run, the red
tests, and anything this prompt got wrong. The last line is the measured clock line. Commit with the ids, including anything
Cowork staged.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-057
# R-057 — approved posts go to X through social_publisher, at their time or within 10 minutes; dry run until Marc flips the switch
```
