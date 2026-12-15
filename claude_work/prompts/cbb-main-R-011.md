# cbb-main-R-011 — The reviewer app: pipeline, data quality, the post queue with its graphics, agent history

**Session:** `main` · **Request:** R-011 · **Requirements:** FR-50, FR-51, FR-52, AG-05, AG-06
**Estimated run time:** 20–45 minutes: a new Streamlit build on queries the notebooks already prove.
**CBBD API calls: zero. Claude calls: zero.** Not a long live job.

Read `CLAUDE.md` first. Then read REQUIREMENTS.md section 5.7, the R-044 report, and both notebooks:
`notebooks/explore_raw.ipynb` Part 2 and `notebooks/explore_marts.ipynb`. Their queries already run clean against the
real tables, so reuse them rather than writing new ones.

## Why

The capstone is demoed and graded through this app (deliverable 3: a screen recording of Pipeline, Live, Data quality,
Content calendar and Agent history). It is also where Marc reviews queued posts. Today review is a script
(`scripts/review_post.py`), and the graphics sit as files in `data/posts/`.

## Tasks

1. **App structure.** `app/streamlit_app.py` with pages under `app/pages/`.
   - Snowflake opens through the project's tagged connection with `dag=app`, `task=<page>` (OP-20). Cache query results
     with a short TTL (FR-52).
   - The app is read-only, except the review actions in task 3.
   - Keep `app/explore_raw.py` as it is, the raw-file browser.

2. **Pages (FR-50).**
   - **Pipeline:**
     - the latest `cbb_daily` runs from `ops.pipeline_run_log`: date, status, the dates loaded, dbt counts and quarantine
       share;
     - when the next run is due;
     - the FR-40 row count on `fct_plays`, with its query shown;
     - API calls this month against the 75,000 pool, by day and caller;
     - freshness of every raw table.
   - **Live:** a clear placeholder that says the live poller is R-008 and not built yet. Do not fake data (NFR-03).
   - **Data quality:**
     - the latest dbt test results and their warnings, from the run-log summary;
     - every quarantined game with its rule and the numbers behind it;
     - total, validated and quarantined game counts.
   - **Content calendar:** the post queue, newest first, filterable by series, week and status. For each post show:
     - the text and its length, and the **graphic**, read from the path in `images`;
     - the footnotes, as a small table;
     - the evidence rows from the action log;
     - the status.

     Buttons: **Approve** and **Reject**. Reject requires a reason.
   - **Agent history:** `ops.agent_action_log`, newest first: series, outcome (skips included, with the blocking rule),
     decision, model, prompt version, tokens. Paginated (FR-52).

3. **Review actions.** Approve and Reject go through the same code as `scripts/review_post.py`: one function, two
   callers. Each writes the `review_status` change and a `human_review` row in the action log. Rejecting frees the weekly
   slot (R-044). A post that is not `ready_for_review` cannot be approved or rejected again. Test both paths.

4. **Filters (FR-51).** Season, conference, team and date range on Pipeline, Data quality and Content calendar, wherever
   the data has those fields. Empty and failed states say why (FR-52): "no posts this week", "the live poller is not
   built (R-008)", "Snowflake unreachable: …".

5. **Prove it.**
   - Run the app headless.
   - Take a screenshot of each page with real data (Playwright, or Streamlit's testing tools) and commit the screenshots
     under `docs/screens/`.
   - Approve one post and reject another on the real queue, showing the before and after in the action log.
   - The R-044 slate post was written Monday with no lines. **Reject it** with the reason "rebuild on Saturday's
     lines" so the slot frees for the scheduled Saturday run (R-044 finding 2), and **approve nothing else unless Marc
     says so**. Use test rows for the approve path: create one test post, approve it, then delete it, or mark it clearly
     as a test.

6. **README.** How to start the app (the command, and a port that does not clash with Airflow on 8081 or dbt docs on
   8082), and what each page shows.

7. **Green.** Run `pytest -q`. No dbt change is expected.

## Out of scope

The live poller (R-008), alerts (R-047), news (R-009), REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-011-report.md` with:
- the page list, with a screenshot path for each;
- the review-action evidence;
- the start command and port;
- the red test names;
- findings, and anything not verified.

The last line is the measured clock line. Commit with the ids, including anything Cowork staged.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-011
# R-011 — Streamlit reviewer app: pipeline, data quality, post queue with graphics and approve/reject, agent history
```
