# cbb-main-R-057 — report: approved posts go to X through social_publisher (dry run until Marc flips the switch)

**Requests:** R-056, R-057 · **Requirements:** AG-05, AG-06, AG-09, OP-10, OP-12 · `REQUIREMENTS.md` not edited (Cowork changes the out-of-scope line and AG-06 from this report).
**Dependency:** `soc-main-R-011` is committed (soc commit be216f7). Every call to soc this round was a `dry_run`; no X call, no token, no live post.

## Result

`pytest -q`: **213 passed** (190 before, 23 new in `tests/test_publish.py`, plus the changed DAG-integrity and review tests). `dbt build` not re-run: no dbt file changed this round. gitleaks: no leaks.
The `cbb_publish` DAG ran twice on its own schedule with `publish.live: false`. The first run exposed a bug (below); the second handed the approved 12-21 movers post to soc as a dry run.

## Columns added to `ops.post_queue` (live table, by `scripts/r057_migrate.py`, idempotent; also in `setup_statements`)

`approved_at_utc`, `approved_text_sha256`, `publish_status`, `platform_post_id`, `platform_url`, `published_at_utc`, `publish_error`, `publish_manifest` (variant, the manifest last handed to soc). The one post approved before this round (movers `259774b6`) was pinned: its hash is `sha2(post_text, 256)` in Snowflake and I checked it equals the Python hash of the text; its time is the review time from `agent_action_log` (2026-12-22 08:01:10 UTC).
Approval (`review_post`) now stores the hash of the exact text and the time, in one update that also matches the text that was read, so a text change between reading and approving approves nothing.

## Publish times (config `agent.series.<series>.publish`, Pacific; Marc may change them)

| series | publish time |
|---|---|
| digest | 8:00 AM the day after its date (today) |
| upcoming, standouts, leaders | Sunday 9:00 AM (the day after the period's Saturday) |
| slate | Friday 9:00 AM |
| movers | Monday 5:00 PM (the poll week's Monday) |
| saturday_live | as soon as approved |

Stored as `scheduled_for_utc` (and `embargo_until_utc`) when `queue_post` queues the post; the period key still comes from the posting time. **Due = the later of `scheduled_for_utc` and `approved_at_utc`.** Tested per series, including winter (UTC-8) and summer (UTC-7).

## The DAG: `cbb_publish`

Every 10 minutes (`publish.cron`), created paused, no outlets, scheduled on no asset (asserted in `test_dag_integrity.py`). Tasks: `hand_over` then `record_run` (one run-log row per 10-minute slot, `FREQUENT_DAGS` in `airflow_common`). R-047 failure callback and the reference defaults are on it. `hand_over` selects approved, pinned, due posts that are unpublished (or `waiting`/`failed`; a `dry_run` row again only once `live` is true), oldest first, and runs `uv run --directory <soc_repo> publish-external` once per post with the manifest on stdin. Absolute `uv` and soc paths are in config (`publish.uv`, `publish.soc_repo`).
Outcomes: `published` → `published_to_x`; `dry_run` → `published_to_sandbox`; `waiting` (soc's switch off, daily cap, 30-minute gap, another run active) is not logged and stops the pass; `refused` for anything else (a hash mismatch) waits for Marc; `failed` is retried next run; `outcome_unknown` is never selected again and posts an alert (an unreadable answer after a live request counts as unknown, never failed).

## The switch

`publish.live` in `include/cbb/config.yaml` (default `false`): every hand-over is `dry_run: true`. The README ("Publishing to X (R-057)") says where it is and the order Marc flips things: `uv run x-login`, `X_PUBLISH_ENABLED=1` in soc's `.env`, then `publish.live: true`. Either switch off gives `dry_run` or `waiting`, never a post.

## First dry run (real, scheduled run `scheduled__2026-12-22T09:10:00+00:00`, success)

Row `259774b6-0741-42fe-9193-2311bf1ba1df` (movers): `review_status approved`, `publish_status dry_run`, `platform_post_id`/`platform_url`/`published_at_utc` null, `publish_error` "X_PUBLISH_ENABLED is off, so a live request would be refused" (soc's note). `agent_action_log`: `publish` / `published_to_sandbox`. Published rows in `post_queue`: 0.
Manifest sent (stored in `publish_manifest`): `source cbb`, `source_post_id 259774b6-…`, `platform x`, the 238-character text, `approved_text_sha256 1e9e0310d47fa582cb6eaf370a6c4c1f48315c9179315f5f67304cff358e7a92`, `approved_at_utc 2026-12-22T08:01:10Z`, `approved_by marc`, `images ["/Users/marcalexander/automagical/bootcamp_ai_engr/capstone_cbb/data/posts/259774b6-0741-42fe-9193-2311bf1ba1df.png"]`, `allow_link false`, `dry_run true`. No token or secret is in it.

## Reviewer app

Content calendar shows each post's publish status, its due time in Pacific (`Tue 2026-12-22 12:01 AM PT` for this post), a link to X for a published post, the last answer from soc, and says an approved text is fixed. There is no edit path for post text anywhere in the app; the hash makes any other route fail at soc. Checked by running the page with Streamlit's `AppTest` against the live table: no exception.

## Red tests (staged breaks, each restored)

| break | test that went red |
|---|---|
| `due_posts` stops requiring `review_status = 'approved'` | **came back green first** (below); after the fix `test_a_post_that_was_not_approved_is_never_sent` |
| due-time comparison removed | `test_approved_but_not_due_is_not_sent_and_due_is_sent_once`, `test_due_is_the_later_of_the_series_time_and_the_approval` |
| a `published` post stays selectable | `test_approved_but_not_due_is_not_sent_and_due_is_sent_once` (the second run sent it again) |
| manifest hashes the current text instead of the approved one | `test_text_changed_after_approval_is_refused_on_the_hash_and_the_row_says_so` |
| `live: false` no longer forces `dry_run` | `test_live_false_means_only_dry_runs_and_each_is_made_once`, `test_the_manifest_has_absolute_images_the_hash_the_switch_and_no_token` |
| soc called with the `-` argument (the real bug) | 10 tests, first `test_a_failure_is_retried_next_run`, through the fake soc's exact-command assertion |

**Finding: the first break was green.** `test_a_post_that_was_not_approved_is_never_sent` set a status on a row that had no pin, so `approved_text_sha256 is not null` kept it back by itself. The test now approves first (pin and time exist) and then flips the status; the same break then fails it.

## What this prompt, and my first version, got wrong

- **`publish-external -` is not stdin.** soc reads stdin only with *no* argument; `-` is opened as a file name. The README's "or the manifest on stdin" does not show the form. My fake soc did not check the command, so 213 tests were green while the first real run answered `refused: the manifest could not be read as JSON … '-'`. Fixed (no argument) and the fake now asserts the exact command line. That attempt is still in `agent_action_log` as a `refused` row (09:01:05 UTC); I reset only that row's publish columns so the post was picked up again.
- The prompt's "`published_to_sandbox` for a dry run" is used as written; `OUTCOMES` in `mcp/service.py` (the MCP tool's list) was not changed because `cbb_publish` writes the action row directly.
- A dry run in soc also goes through soc's cap and gap checks and writes a ledger row in soc's own `POST_QUEUE`; a dry run can therefore come back `waiting`. That is soc's behaviour, not changed.
- `scheduled_for_utc` now holds the publish time, not the posting time. `featured_game_ids` still matches on the ISO week of it; every publish time falls in the same ISO week as its posting, so nothing changes.

## Standing facts and what is open

- **`cbb_publish` is unpaused now** (the round's task 7), so any post Marc approves is dry-run within 10 minutes of approval, once per post. Nothing goes to X until he flips both switches.
- The five old-key posts (`09e25e9d`, `bb686cb9`, `dc52973d`, `9ea844cf`, `1300c234`) and the four 12-21 posts (`0b02c557`, `6cf5b8d8`, `b319034a`, `9f339bcd`) are still `ready_for_review`; if Marc approves an old one it is due at once and, once live, would post stale content. Reject the old ones first.
- Not verified: a live hand-over (by design), the `waiting` path against the real soc (covered by the fake only), and a real approval through the app's button (the approval path is tested on SQLite; the 12-21 movers post was pinned by the backfill, not by a click).

Files: `include/cbb/publish.py`, `dags/cbb_publish.py`, `scripts/r057_migrate.py`, `tests/test_publish.py` (new); `include/cbb/{config.yaml,queries.py,review.py,airflow_common.py,mcp/service.py}`, `app/pages/4_Content_calendar.py`, `tests/{test_review,test_dag_integrity}.py`, `README.md`, `CLAUDE.md`, `docs/pipeline_map.html`.

**Start 2026-12-22 12:56 AM / End 1:11 AM : 14:47**
