# cbb-main-R-010 — The weekly agent: an MCP server for its tools, a footnote-checked post queue, an action log

**Session:** `main` · **Requests:** R-041, then R-010 · **Requirements:** AG-01 to AG-08, FR-36, OP-10, OP-20, OP-21,
OP-23, NFR-01, the DQ demonstration's agent step (REQUIREMENTS.md section 6)
**Estimated run time:** 40–90 minutes. It is a new build with live LLM calls, longer than the 10–25-minute dbt rounds but
with no data load. **CBBD API calls: zero. Claude API calls: a few dozen** (fixtures plus one live run per series),
on the class credential. Not a long live job.

Read `CLAUDE.md` first, then REQUIREMENTS.md section 5.6 (AG-01 to AG-08) and the R-030 and R-038 reports.

## Decisions already made

- **D5 (Marc, 2026-12-14): the agent's tools are an MCP server.** The agent reaches data and writes results **only**
  through the server's tools. "The agent reads validated marts only" (AG-03) is enforced by what the server exposes, not
  by the prompt.
- The queue is the action (scope section 2): nothing is posted to a real platform.
- `cbb_weekly_agent` is created **paused** and stays paused. Unpausing spends the class Claude credential every week,
  so Marc decides.

## Tasks

0. **R-041: a missing line counts as an average line.** Background, measured by Cowork from the daily landing files
   (R-042). The model is already one-to-many: one row per game per sportsbook in `stg_cbbd__lines`, each with spread,
   total, moneylines and openers. The gap is in the source: CBBD returns lines only about a day before tip-off. As of
   2026-12-14 12:49 UTC, 10 of 21 games on 12-15 had lines and none of the 400+ games from 12-16 on, from 2 books
   (Bovada, Draft Kings). So a missing line is normal for anything more than a day out.
   - R-039's renormalizing over-corrects: a game without a line scores as if its closeness matched its other parts. In
     `mart_upcoming_games`, impute closeness for a no-line game as the **season median closeness of games that have a
     line**, so a line arriving can move the score up or down. Keep `has_line`.
   - Update the R-039 unit test to the new rule and watch it fail on the old one.
   - Give the standout thresholds a unit test of their own (R-038 finding 5): points floor, z floor, minimum earlier
     games, the cap.
   - Show the new upcoming top 10 and the weekend slate.

1. **Ops tables.** Create `ops.post_queue` (AG-05) and `ops.agent_action_log` (AG-06) through `scripts/setup_snowflake.py`
   with exactly the columns in REQUIREMENTS.md. `content_hash` is unique in the queue.

2. **The MCP server (`include/cbb/mcp/`).**
   - Use the official Python MCP SDK, pinned exactly (NFR-02), over stdio.
   - Tools, each returning small JSON:
     - `gate_status(series)`: is the data behind this series usable? Report the latest `cbb_daily` run status and date
       from `ops.pipeline_run_log`, the quarantine share, and the freshness of the marts the series reads. Say
       `blocked` with the rule when not usable.
     - `get_candidates(series, limit)`: rows from that series' content mart only (`mart_upcoming_games`,
       `mart_weekend_slate`, `mart_stat_leaders`, `mart_standout_games`, `mart_ranking_movers`), with ids and the
       numbers a post may cite.
     - `queue_post(series, platform, text, footnotes, scheduled_for_utc)`: runs the AG-04 validator first. Every number
       in `text` must match a footnote, and every footnote must match the value in the mart row it names, by id. It
       rejects with the reason, or inserts with `review_status = ready_for_review` and returns `post_id`. Rerunning the
       same post inserts nothing (`content_hash`).
     - `log_action(...)`: writes `ops.agent_action_log` (AG-06).
   - The server opens Snowflake through the tagged connection (OP-20; `dag`/`task` from the caller, `dag=manual` by hand).
     It reads only the five content marts, `ops.pipeline_run_log` and the quarantine summary, through an allowlist in
     code. No tool takes SQL or a table name.
   - Tests:
     - the tool list is exactly these four;
     - a request for any other table is refused;
     - the validator rejects a post with an unfootnoted number and one with a footnote whose value does not match the
       mart.

     Watch each fail when its guard is removed.

3. **The agent (`include/cbb/agent/`).** One run per series. The agent connects to the server as an MCP client, then:
   1. calls `gate_status`. If blocked, logs `skipped_data_quality` with the blocking rule and stops (AG-03);
   2. calls `get_candidates`. The deterministic pre-filtering (AG-02) is already in the marts;
   3. asks Claude, with the candidates only, to pick the stories and draft the post: which ones, why, and the
      footnotes;
   4. calls `queue_post`. On a validator rejection, it may redraft at most twice, then logs the failure;
   5. calls `log_action` with evidence, decision, action, outcome, model, `prompt_version`, and tokens in and out.

   Settings live in `config.yaml` under `agent:`: the model (choose one the class credential can use, and record it),
   the platform (default `x`, 280 characters; `linkedin` allowed), `prompt_version`, and the series schedule.
   - Prompts are files in the repo, versioned.
   - The key comes from `.env` (`ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` if set), never from code (AG-08, NFR-01).
   - Every number in a post comes from a tool result. No superlative appears without the stat behind it (AG-04).

4. **Fixtures (AG-07).**
   - Freeze a real snapshot of the five marts into `agent/fixtures/` (real rows, labeled as fixtures, NFR-03).
   - Run the agent on it in a dry-run mode that writes no rows, and commit 5 sample posts per series with their
     footnotes and the decision text.
   - Read them yourself: flag any post that a sports fan would find wrong, odd or dull, and say why.

5. **One live run per series** against the real marts, through the server, writing to the real queue and log.
   - Show the queue rows (text, length, footnotes, status) and the action-log rows (decision, outcome, tokens).
   - Rerun one series and show that no duplicate gets queued.

6. **The DQ demonstration, agent step (section 6).** Make one series' gate report `blocked`, through a scratch or
   override path, never by corrupting real data. Run it and show the `skipped_data_quality` row with the rule. Then
   restore.

7. **Airflow `cbb_weekly_agent`** (AG-01, OP-10, OP-23):
   - one task per series, on its day, each starting the agent for that series;
   - schedule in `config.yaml`, UTC, with a sensible default spread over the week (say which). **Any series that cites
     lines runs after the daily load that brings them** (R-042). The weekend slate goes out after the 00:00 UTC Saturday
     `cbb_daily` run (Friday evening Pacific), when Saturday's lines exist. A post must say "no line yet" rather than
     leave a line out silently, and must never estimate one;
   - follows the course-search logging standard (§8.1), ends with `record_run`, and passes the DAG integrity test;
   - **created paused and left paused.** Prove each task once with `airflow dags test` in a throwaway home. Each one
     makes LLM calls, so do it once.

8. **Claude Desktop (the demo path).** Document in the README how to add this MCP server to Claude Desktop and ask it
   things such as "what are this weekend's best games?". Verify it by running the server's tool list from a client, not
   only by writing the steps.

## Out of scope

Posting to real platforms, news (R-009), the live poller (R-008), the reviewer app (R-011), R-037 (schema ownership), and
REQUIREMENTS.md.

## Report

Write `claude_work/reports/cbb-main-R-010-report.md`. Include:
- the R-041 before and after;
- the tool list;
- the validator rejections;
- the sample posts you flagged;
- the live queue and log rows;
- the skipped run;
- the DAG schedule;
- the model used and the token totals;
- the red test names;
- findings, and anything not verified.

The last line is the measured clock line. Commit with the ids, including anything Cowork staged.

End the reply with the report link, then this handoff cell, then the measured clock line:

```
project-round-close cbb-main-R-010
# R-010 — weekly agent through an MCP server: footnote-checked post queue, action log, fixtures, DQ skip, DAG paused
```
