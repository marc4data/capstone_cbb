# cbb-main-R-011 report: Streamlit reviewer app

FR-50, FR-51, FR-52, AG-05, AG-06. CBBD calls: 0. Claude calls: 0. dbt: not run (no dbt change).

## Pages and screenshots (real Snowflake data, headless Chrome via DevTools)

| Page | File | Screenshot |
|---|---|---|
| Home | app/streamlit_app.py | docs/screens/home.png |
| Pipeline | app/pages/1_Pipeline.py | docs/screens/pipeline.png |
| Live (placeholder, R-008 not built) | app/pages/2_Live.py | docs/screens/live.png |
| Data quality | app/pages/3_Data_quality.py | docs/screens/data_quality.png |
| Content calendar | app/pages/4_Content_calendar.py | docs/screens/content_calendar.png |
| Agent history | app/pages/5_Agent_history.py | docs/screens/agent_history.png |

Shared code: app/lib.py (tagged connection dag=app, task=page; cached queries 60 s / 900 s; "Snowflake unreachable" message). app/explore_raw.py untouched.
The calendar screenshot was taken before the slate post was rejected (5 ready posts); agent_history.png was taken after, and shows both review rows.

## Review actions (same function as scripts/review_post.py: cbb.review.review_post)

Run against the real queue (script in the session scratchpad, run as dag=app, task=r011_proof):
- BEFORE: slate had 1 ready_for_review, 1 rejected; 5 human_review rows, all from R-044.
- TEST post inserted (series "test", text "TEST POST (R-011): delete me"), approved -> `approved`, logged `human_review / approved` (07:43:41 UTC). A second review was refused: "post ... is approved: only a ready_for_review post can be rejected". The test post row was then deleted; its action-log row stays, labelled series "test".
- Slate post d655a3f2-14fc-4da5-b282-8f37113633c2 rejected, reason "rebuild on Saturday's lines", logged `human_review / rejected` (07:43:44 UTC). AFTER: slate has 0 ready_for_review and 2 rejected, so Saturday's run can queue a new slate. Nothing else approved.
- Snowflake `cursor.rowcount` returns 1 for the guarded UPDATE (verified live), so the not-ready check works on the real connector, not only in SQLite tests.

## Tests and guards watched failing

`pytest -q`: 144 passed (136 + 8 new in tests/test_review.py).
- Break 1, removed `and review_status = 'ready_for_review'` from `queries.set_review_status`: red = test_a_reviewed_post_cannot_be_reviewed_again[approve-approve], [reject-approve], [approve-reject]. Restored.
- Break 2, disabled the reason check in `review_post`: red = test_reject_needs_a_reason_and_changes_nothing_without_one. Restored.

## Start command and port

`PYTHONPATH=include .venv-dev/bin/streamlit run app/streamlit_app.py --server.port 8601` (8601; Airflow 8081, dbt docs 8082 not touched). README section "The reviewer app (R-011)". I started the app myself for the screenshots and stopped it by pid.

## Findings

1. Connection lifetime: `tagged_connection` is a context manager that closes the session when collected; the first run failed with "Connection is closed" on every page. Fixed by holding the manager in lib.py.
2. Date filters defaulted to the local day; at night Pacific the UTC day is already tomorrow, which hid the newest rows (agent history showed 22 of 24). Fixed: defaults use the UTC day (CLAUDE.md rule 6).
3. Data quality: a 400-day default range hid 2 of 19 quarantined games; default is now the data's own range.
4. `post_queue` has no created-at column, so "newest first" uses the queued action-log row's time; a post with no queued row falls back to scheduled_for_utc.
5. The conference filter does not apply to posts (they name teams and players); the calendar offers a text search instead. Team and conference filters on Data quality work through fct_game + dim_team_season; two quarantined games have no conference (None).
6. `pipeline_run_log` holds successful runs only; failed runs are in Airflow. The API call log starts 2026-12-12 with 129 calls; the 5,054-call raw pull is only in logs/api_calls.jsonl.
7. Post graphics live under git-ignored data/posts/ on this machine; elsewhere the page warns "Graphic not found".
8. The Agent history table has no skip rows yet in the default range; the blocking-rule column reads `decision:rule` and was verified only to render (None), not against a real skip row.

## Not verified

- Clicking the Approve and Reject buttons in the browser: the same function was exercised against Snowflake by script and by 8 unit tests, but no browser click was driven.
- Page screenshots show Streamlit's full-height canvas, so there is blank space below the content.
- Pipeline FR-40 note: 4,016,945 plays, equal to distinct play_id (measured by the page's own query).

**Start 2026-12-14 11:37 PM / End 11:46 PM : 08:17**
