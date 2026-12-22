# NCAA Men's Basketball Content Pipeline — Project Requirements

**Owner:** Marc Alexander · **Course:** DataExpert.io Senior AI Analytics Engineering Boot Camp (capstone)
**Version:** 1.3 draft (Astro standalone; Airflow logging standard §8.1; DQ-02/03 aligned with the API, R-007; FR-30 naming convention, R-033) · **Date:** 2026-12-11 · **Deadline:** 2027-01-04 11:59 PM PT

This document is the build specification for Claude Code. It supersedes the 2026-11-30 proposal where
they differ, and folds in the instructor feedback of 2026-12-01. Requirement ids (`FR-`, `NFR-`, `DQ-`,
`AG-`, `OP-`) are stable: reference them in commits, prompts and reports.

**Keywords.** MUST = required for the capstone to pass. SHOULD = expected unless a round reports why
not. MAY = optional, only if time allows.

---

## 1. Goal

Turn real NCAA men's basketball data into a weekly series of social posts. An agent writes the posts,
and only from data that has passed a quality gate. The pipeline demonstrates four distinct loading
patterns (§4), an open-table-format landing zone (Iceberg), a governed dbt layer in Snowflake, an
auditable agent and a Streamlit reviewer app.

## 2. Scope

**In scope:** CBBD API (games, plays, player and team box scores, rankings, live scoreboard); NCAA.com
news via the open-source `ncaa-api` wrapper; Iceberg landing on AWS Glue; Snowflake + dbt; Airflow
orchestration with the Astro CLI in standalone mode (no Docker); Claude-API agent; Streamlit app.

**Out of scope:** posting to social platforms directly. Approved posts go to X (@marc4data) only through Marc's
social_publisher project, which alone holds the X token (R-056, R-057, Marc 2026-12-22); the capstone never holds a
platform credential, and nothing is sent until `publish.live` and social_publisher's `X_PUBLISH_ENABLED` are both on; live play-by-play (CBBD does not supply it at live cadence; live data is scores only); betting
models; women's basketball.

**Deferred, decide in agent week:** exposing the agent's tools through an MCP server (see §12).

## 3. Architecture

```
CBBD API ─┬─ daily batch ─► PyIceberg (WAP: write → audit → publish) ─► Iceberg on S3 / AWS Glue ─┐
          │                                                                                         ├─► Snowflake (linked Glue catalog) ─► dbt staging ─► marts ─► quality gate ─► agent ─► ops.post_queue
          └─ live poller ─► Snowflake RAW (append snapshots + MERGE current state) ────────────────┘                                                                    │
NCAA.com news ─► Iceberg raw ─► LLM extraction ─► stg_news_facts ───────────────────────────────────────────────────────────────────────────────────────────────────────┘
                                                                                                    Streamlit reads marts + ops.*
```

The Iceberg pattern follows the class infrastructure: `GLUE_ICEBERG_INT` catalog integration, a
Snowflake database linked to that catalog, PyIceberg with the Glue catalog, and AWS credentials from
DataExpert onboarding.

## 4. Loading patterns (the four the project demonstrates)

| # | Pattern | Data | Lands in | Cadence |
|---|---|---|---|---|
| L1 | One-time bulk backfill | Historical seasons of games, plays, box scores, rankings | Iceberg (Glue) | Once, resumable |
| L2 | Daily incremental + look-back, write-audit-publish | Yesterday's games plus a look-back window | Iceberg (Glue), via a WAP branch | Daily |
| L3 | Adaptive micro-batch | Live scoreboard | Snowflake native RAW, append + MERGE | 0–2 min, by live-game count |
| L4 | Unstructured daily, change-detected | NCAA.com articles | Iceberg (Glue), then LLM extraction | Daily, new or changed only |

## 5. Functional requirements

### 5.1 Ingestion — batch (L1, L2)

| Id | Requirement | Acceptance |
|---|---|---|
| FR-01 | MUST land CBBD games, plays, player box scores, team box scores and rankings as Iceberg tables in the assigned Glue namespace, one table per endpoint. | Tables visible in Snowflake through the linked catalog database; `select count(*)` works on each. |
| FR-02 | MUST store each raw record with `_loaded_at_utc`, `_run_id`, `_source_endpoint`, `_request_params` and the record as typed columns; nested objects MAY be kept as a JSON string column. | Columns present on every raw table. |
| FR-03 | MUST partition raw tables by `season` and `game_date` (plays, box scores, games) or `season` and `week` (rankings). | `pyiceberg` table metadata shows the partition spec. |
| FR-04 | The backfill MUST be resumable and idempotent: re-running a season or date range writes no duplicate rows. A checkpoint table records completed units. | Re-running a completed season adds 0 rows. |
| FR-05 | The daily load MUST pull the previous UTC game date plus a configurable look-back window (default 3 days) to capture stat corrections. | Corrected rows replace prior versions in marts (by natural key + `_loaded_at_utc`). |
| FR-06 | The daily load MUST use write-audit-publish: write to an Iceberg branch, run audits (row counts > 0 on game days, required keys not null, no duplicate natural keys in the batch), then fast-forward `main`. A failed audit leaves `main` unchanged and alerts. | Demo: a seeded bad batch fails audit; `main` snapshot id unchanged. |
| FR-07 | Before the full backfill, MUST measure the call cost of one season (calls per season, and whether plays are fetched per game or per date) and record it in the README. | Measured number in README, with the command used. |
| FR-08 | SHOULD run Iceberg maintenance (compaction of small files, snapshot expiry) on a weekly schedule. | Maintenance task in Airflow; before/after file counts logged. |

### 5.2 Ingestion — live scores (L3)

CBBD's scoreboard endpoint returns live scores for all games in one call. Lower-level live data is not
available at useful cadence, so live work is scores only.

| Id | Requirement | Acceptance |
|---|---|---|
| FR-10 | MUST compute the number of live games from the schedule: games not final with tipoff in `[now − 3 h, now + 30 min]`. | Unit test on fixed schedule fixtures. |
| FR-11 | MUST poll the scoreboard on a tiered interval chosen from that count. Defaults, all configurable: **idle** (0 live) no calls; **low** (1 to `HIGH_THRESHOLD − 1`) every 10 min; **high** (≥ `HIGH_THRESHOLD`, default 10) every 2 min. | Poll log shows tier changes across a game day. |
| FR-12 | MUST append every poll result to `RAW.LIVE_SCOREBOARD_SNAPSHOTS` (one row per game per poll, with `polled_at_utc` and tier) and MERGE into `RAW.LIVE_GAME_STATE` (one row per game, latest score, status, period, clock). | MERGE is idempotent: replaying a snapshot changes nothing. |
| FR-13 | Live data MUST NOT overwrite official results. When a game is final, the nightly batch (FR-05) is the source of truth; the live row is marked `superseded_by_batch`. | Test: a final game's mart score comes from batch even when live differs. |
| FR-14 | Live landing goes to native Snowflake tables, not Iceberg. **Rationale:** per-minute Iceberg commits create snapshot and small-file churn, and the sync latency of the linked catalog is unverified. Record this decision in the README. | README "Design decisions" entry. |

### 5.3 News and unstructured data (L4)

| Id | Requirement | Acceptance |
|---|---|---|
| FR-20 | MUST land NCAA.com men's basketball articles daily as raw records (full text, source URL, published time) keyed by `source_url`. | Unique on `source_url`. |
| FR-21 | MUST store `content_sha256`; re-extract an article only when its checksum changes. | Second run on unchanged articles makes 0 LLM calls. |
| FR-22 | MUST extract to a strict schema: `event_type` (enum: injury, milestone, streak, coaching, transfer, suspension, other), `subject_type` (team, player, coach), `subject_id`, `headline`, `published_at_utc`, `source_url`, `confidence`, `extraction_model`, `extraction_version`. | `stg_news_facts` tests pass (DQ-08). |
| FR-23 | MUST throttle requests to NCAA.com and confirm the wrapper's use complies with the site's terms and robots rules; record the finding in the README. | README entry. |

### 5.4 Transformation (dbt)

| Id | Requirement | Acceptance |
|---|---|---|
| FR-30 | Staging models MUST cast types, standardize keys and deduplicate to the latest `_loaded_at_utc` per natural key, one per source table, named `stg_[source]__[entity]s` per dbt Labs' convention (source `cbbd` for CBBD, e.g. `stg_cbbd__games`, `stg_cbbd__plays`, `stg_cbbd__player_games`, `stg_cbbd__team_games`, `stg_cbbd__rankings`; later `stg_ncaa__news`, `stg_ncaa__news_facts` and the live game state). Intermediate models are `int_[entity]s_[verb]s`. | `dbt build` green. |
| FR-31 | MUST use CBBD's stable ids (`team_id`, `player_id`, `game_id`, play id) as keys across seasons, never names. Document the handling of name changes, transfers, duplicate names and discontinued teams. | README "Keys" section; relationships tests pass. |
| FR-32 | MUST normalize all times to UTC and also store `local_tz` and `tipoff_local`. "Weekend" and "Monday" logic uses US/Eastern game-local dates, stated in one macro. | Test with a game crossing midnight local time. |
| FR-33 | `dim_team` and `dim_player` MUST be built from dbt snapshots (SCD type 2) so conference, name and position changes keep `valid_from` / `valid_to`. | Snapshot tables exist; a conference change across seasons resolves correctly. |
| FR-34 | Large facts (`fct_plays`, `fct_player_game`, `fct_team_game`) MUST be incremental with `unique_key`, `incremental_strategy='merge'` and an `is_incremental()` window on `game_date` (and on `updated_at` if CBBD supplies it). | Model configs; incremental run touches only the window. |
| FR-35 | `fct_plays` SHOULD be clustered by `season, game_date`. After backfill, capture `SYSTEM$CLUSTERING_INFORMATION` output for the README. | Output in README. |
| FR-36 | Content marts MUST read only from `mart_validated_games`: `mart_upcoming_games`, `mart_weekend_slate`, `mart_stat_leaders`, `mart_standout_games`, `mart_ranking_movers`. | Lineage graph shows no content mart reading an unvalidated fact. |
| FR-37 | Ranking movers MUST use an explicit `ranking_week_start` calendar and store the poll provider and poll date, since polls publish on different days around holidays. | Test on a holiday week. |
| FR-38 | `--full-refresh` on any incremental fact MUST require an explicit variable (`--vars '{allow_full_refresh: true}'`); otherwise the model raises an error. | Running a full refresh without the var fails with a clear message. |

### 5.5 Scale

| Id | Requirement | Acceptance |
|---|---|---|
| FR-40 | `fct_plays` MUST hold more than 1,000,000 rows at one row per play. | `select count(*), count(distinct play_id), min(game_date), max(game_date) from <marts>.fct_plays;` output in README; both counts > 1,000,000 and equal. |

### 5.6 Agent

| Id | Requirement | Acceptance |
|---|---|---|
| AG-01 | MUST run the series on the basketball week (R-052, Pacific days): `upcoming`, `standouts` and `leaders` on Sunday from the asset `cbb_week_loaded`, which only the `cbb_daily` run holding Saturday's last final emits; `slate` on Friday and `digest` (yesterday) every day from `cbb_daily_loaded`; `movers` on Monday afternoon from `cbb_rankings_loaded`, emitted only when `cbb_rankings_weekly` loads a new poll; `saturday_live` hourly on Saturdays from its own schedule, never from or to an asset. One post per series per period it covers (`rules.period_key`: game week, Friday, date, poll week, hour). | Airflow schedules and asset events; one queued post per series per period; staged breaks: a weekday run emits no `cbb_week_loaded`, a Monday with no new poll starts no movers. |
| AG-02 | MUST apply deterministic pre-filters per series before any LLM call, and pass only finalists to the LLM. Starting rules: standout = z-score ≥ 2.5 vs the player's season average and minutes ≥ 20; stat leaders = minimum games played ≥ 60% of team games. Rules live in one config file. | Unit tests on the rules; the LLM prompt receives finalists only. |
| AG-03 | MUST read only validated marts and the gate status; a series whose required data is blocked writes no post and logs `skipped_data_quality` with the blocking rule. | Demo run with a quarantined game. |
| AG-04 | Every number in post copy MUST be traceable: the log stores structured footnotes (`game_id`, `player_id`, stat name, value) for each claim. No superlative without the stat it rests on. | A validator checks each number in the copy against its footnotes; mismatches block the queue write. |
| AG-05 | MUST write to `ops.post_queue` with: `post_id`, `run_id`, `series`, `platform`, `post_text`, `post_len`, `scheduled_for_utc`, `embargo_until_utc`, `review_status` (`ready_for_review`, `approved`, `rejected`), `content_hash` (unique among rows that are not `rejected`, so a rejected post frees its slot for that period), `images` (variant, `[{path, sha256}]`, the AG-09 graphics), `source_rows`. | Schema test; rerunning the same period inserts 0 new rows. |
| AG-06 | MUST log every run to `ops.agent_action_log`: `run_id`, `run_time_utc`, `series`, `evidence`, `decision` (stories chosen with reasons), `action`, `outcome` (`queued`, `skipped_data_quality`, `duplicate_not_queued`, `rejected_by_validator`, `no_candidates`, `error`, `approved`, `rejected` (a human review, action `human_review`), `published_to_sandbox`, `published_to_x` (action `publish`, R-057); added in R-010, R-044 and R-057), `model`, `prompt_version`, tokens in and out. | Rows for every run, including skipped ones. |
| AG-07 | MUST commit a dry-run fixture: five sample posts per series generated from a frozen data fixture. | Files under `agent/fixtures/`. |
| AG-08 | MUST use the class-provided Claude API credential from the environment, never hard-coded. | Secret scan passes. |
| AG-09 | Each series SHOULD post a short text plus a **rendered graphic built deterministically from the same mart rows** (never drawn by the LLM). The formats, from Marc (2026-12-14): **slate**, a classic slate chart for a game day (tip-off time on x, where to watch on y, a good chunk of the day's games); **upcoming**, a table of the best of the best coming up; **leaders**, a table with several metrics per player so readers can compare overall contribution; **standouts**, line charts of each player's game log with ±1 and ±2 standard-deviation guide bands; **movers**, the big moves with the results that caused them (e.g. who a team lost to). The image path is stored with the queued post. | One sample graphic per series in `agent/fixtures/samples/`; a test that rebuilds each from fixture rows. |

### 5.7 Frontend (Streamlit)

| Id | Requirement | Acceptance |
|---|---|---|
| FR-50 | Pages: **Pipeline** (last refresh, row-count query result, load history, API calls this month vs budget), **Live** (current game state, poll tier, last poll time), **Data quality** (latest test results, quarantined games with the rule each failed), **Content calendar** (posts, their evidence rows and news facts, queue status), **Agent history** (full action log, including skips and why). | Walkthrough recording. |
| FR-51 | Filters: season, conference, team, date range. | Filters work on Pipeline, Data quality and Content calendar. |
| FR-52 | Empty and failed states MUST say why (e.g. "no live games", "series skipped: rule X"). Long logs paginate; expensive queries are cached. | Manual check. |

## 6. Data quality (the gate)

| Id | Test | Type | Behavior on failure |
|---|---|---|---|
| DQ-01 | `unique` + `not_null` on play, game, player, team keys | Key integrity | Quarantine |
| DQ-02 | `relationships`: plays and stat lines to games; games to teams, with at least one Division I team per game (the `teams` endpoint lists only Division I; R-007 found 1,152 games with a non-Division I opponent, flagged in `fct_game`) | Key integrity | Quarantine |
| DQ-03 | `accepted_values`: game status as the API spells it (scheduled, in_progress, final, postponed, cancelled, forfeit); period (1, 2, OT, 2OT, 3OT+); game kind (regular, tournament, postseason, exhibition). The API's `TRNMNT` covers early-season events as well as conference tournaments, so a separate "conference tournament" value cannot be derived (R-007 findings 3, 4) | Domain | Quarantine |
| DQ-04 | Exhibitions and scrimmages excluded from leaders and standouts | Domain | Filtered, not failed |
| DQ-05 | Player points sum equals team points, allowing a `TEAM` pseudo-player and a tolerance of 0; log the delta | Basketball rule | **Warn** and log the delta; quarantine only when the delta exceeds the tolerance and no `TEAM` line explains it |
| DQ-06 | Final scores and minutes within plausible ranges (configurable) | Basketball rule | Quarantine |
| DQ-07 | Source freshness on RAW tables (warn after 30 h, error after 54 h during the season) | Freshness | Alert |
| DQ-08 | News facts: `accepted_values` on `event_type`; `unique` on `source_url`; `relationships` to `dim_team` / `dim_player`; `not_null` on `published_at_utc` | Extraction | Quarantine the fact |
| DQ-09 | Unit tests (dbt unit tests) on the standout z-score and the box-score sum macro | Logic | Build fails |

Failing rows are kept with `store_failures`. `mart_validated_games` excludes any game with a
quarantining failure, and the reason is visible in the app.

**Demonstration (MUST):** a green `dbt build`, then one deliberately altered box score in a test copy of
the raw data, a rerun showing the named failing test, the quarantined `game_id` and `rule_failed`, and
the agent logging `skipped_data_quality`.

## 7. API budget (CBBD: 75,000 calls / month per `GET /info`, a pool shared with the football project; resets on the 1st, UTC)

| Id | Requirement | Acceptance |
|---|---|---|
| OP-01 | MUST log every CBBD call to `ops.api_call_log` (`called_at_utc`, endpoint, params, status, latency, `run_id`, caller: backfill, daily, live, adhoc). | Row per call. |
| OP-02 | MUST enforce a monthly live-polling cap (default 15,000 calls). At 80% of the cap, high tier steps down to low; at 100%, live polling stops until the month resets. Alert on each step. | Test with a mocked call count. |
| OP-03 | MUST stop the backfill if month-to-date calls across all callers would exceed a configurable ceiling (default 55,000), leaving headroom for football and live. | Test with a mocked count. |
| OP-04 | Retries MUST use exponential backoff with jitter, honor `429` / `Retry-After`, and cap at 5 attempts. | Unit test with a mocked 429. |

**Working estimate, to be replaced by measured numbers:** daily batch ~1,000–1,500 calls/month; live
scoreboard ~4,500–9,000 calls/month; backfill unknown until FR-07 measures it.

## 8. Orchestration and operations

| Id | Requirement | Acceptance |
|---|---|---|
| OP-10 | Orchestrate with Airflow run by the Astro CLI in **standalone mode, not Docker**. DAGs: `cbb_backfill` (manual), `cbb_daily` (load → WAP publish → `dbt build` → freshness → alert), `cbb_live_scores` (every minute; a short-circuit task decides whether this minute's tier is due), `cbb_news_daily`, `cbb_weekly_agent` (one task per series, by day), `cbb_iceberg_maintenance` (weekly). All schedules in UTC. | DAGs import cleanly; DAG integrity test passes. |
| OP-11 | Every task MUST be idempotent for its logical date; `max_active_runs=1` on loaders. | Rerun of a date produces identical row counts. |
| OP-12 | MUST alert to a webhook (`ALERT_WEBHOOK_URL`, Slack-compatible) on: audit failure, test failure, `skipped_data_quality`, freshness error, budget step-down. The message carries `run_id` and a link to the app's Data quality page. | Test alert received. |
| OP-13 | MUST log every run to `ops.pipeline_run_log` as specified in §8.1 (OP-22). | App Pipeline page reads it. |
| OP-14 | MUST commit to named warehouses: one for loads, one for dbt and the app. Record backfill, daily and `dbt build` runtime and credits in the README. | README table with measured values. |

### 8.1 Airflow logging standard

**Reference implementation:** `w3d1_airflow/dags/dataexpert_course_search_pipeline.py`, with its helpers
in `w3d1_airflow/dags/dataexpert_day2/course_search.py` and `queries.py`, and the observability
queries in `w3d1_airflow/homework/query dag run metadata.sql`. Every DAG in this project MUST follow
that pattern. Where this section and the reference differ, the reference wins and the difference is
reported as a finding.

| Id | Requirement | Acceptance |
|---|---|---|
| OP-20 | **Every Snowflake query is tagged.** Tasks open Snowflake only through one context manager that sets `QUERY_TAG` to compact JSON `{"dag", "task", "ds", "run"}`, with values reduced to a safe character set (the reference's `query_tag` / `set_query_tag`). No untagged connections anywhere in `include/cbb/`. | The per-run, per-task `QUERY_HISTORY` query returns rows for every task of a run. |
| OP-21 | **Every task returns a small JSON summary** (counts, ids, actions taken, Iceberg snapshot ids), never data. XCom carries summaries only. | Code review; no task returns a DataFrame or row list. |
| OP-22 | **Every DAG ends with a `record_run` task** that writes the collected summaries to `ops.pipeline_run_log` (`dag_id`, `ds`, `interval_start_utc`, `airflow_run_id`, `summary` VARIANT, `recorded_at_utc`) as a **delete-then-insert in one transaction**, keyed on `dag_id` + `interval_start_utc`, so reruns replace rather than duplicate. It runs only after the DAG's final verification task succeeds. For daily DAGs the interval start is the `ds`; for `cbb_live_scores` it is the minute. | Rerunning a date leaves exactly one row for it. |
| OP-23 | **DAG defaults match the reference:** `doc_md` describing stages, parameters and rerun safety; `start_date` in UTC; `catchup` set deliberately with a comment; `is_paused_upon_creation=True`; `max_active_runs=1`; `dagrun_timeout`; `default_args` with `retries=2`, `retry_delay` 2 min, `retry_exponential_backoff=True`, `max_retry_delay` 15 min, `execution_timeout` 20 min (overridden per task where needed); typed `Param`s for run options; one `TaskGroup` per stage; sensors in `mode="reschedule"`. | DAG integrity test asserts these settings on every DAG. |
| OP-24 | **Run date handling matches the reference:** the `RUN_DS` template that falls back to `dag_run.run_after` for manual runs, task parameters named `run_ds` (never `ds`), and validation through a `parse_ds` helper. | Unit test: a manual run without a logical date gets a valid date. |
| OP-25 | **DAG files only wire tasks.** SQL lives in a `queries.py` module; step logic lives in the `include/cbb/` package. | Code review. |
| OP-26 | **Work outside Snowflake is logged explicitly.** `QUERY_HISTORY` only sees Snowflake queries, so CBBD and NCAA.com calls go to `ops.api_call_log` (OP-01), and PyIceberg writes report table, snapshot id and rows written in the task summary. Each of these records carries the same `dag` / `task` / `ds` / `run` fields as the query tag, so one run can be joined across all three sources. | A run's tag joins `QUERY_HISTORY`, `ops.api_call_log` and `ops.pipeline_run_log`. |
| OP-27 | **Commit the observability queries** in `sql/observability.sql`: per run and task (queries, failures, seconds) and every query one task ran, adapted from the reference, plus the cross-source join from OP-26. The README states the known limits: `INFORMATION_SCHEMA.QUERY_HISTORY` covers 7 days and at most 10,000 queries; filter with `WHERE start_time > …` rather than `END_TIME_RANGE_START`; credits are not visible to `ALL_USERS_ROLE`. | File committed; README section present. |

## 9. Non-functional requirements

| Id | Requirement |
|---|---|
| NFR-01 | **Secrets:** API keys, PAT, AWS keys and the Claude key live in `.env` (git-ignored) or the runner's secret store. Never in code, DAG config, Snowflake tables or logs. A pre-commit secret scan runs on every commit. |
| NFR-02 | **Reproducibility:** pin Python and package versions (`requirements.txt` with exact pins; the PyIceberg pin follows the class repo). Airflow runs under the Astro CLI in standalone mode, not Docker; the README gives the exact standalone setup and start steps a grader can follow, and lists every env var. |
| NFR-03 | **Real data only.** No synthetic rows in RAW or marts. Test fixtures are frozen real samples, stored under `tests/fixtures/` and labelled as fixtures. |
| NFR-04 | **Time:** every stored timestamp is UTC and named `*_utc`. |
| NFR-05 | **Tests:** `pytest` for Python (rules, polling tiers, budget guard, retries); dbt tests and unit tests for SQL. CI-style command: `pytest && dbt build`. |
| NFR-06 | **Cost:** warehouses auto-suspend at 60 s; LLM calls only on finalists and changed articles. |

## 10. Deliverables (what the grader receives)

1. GitHub repository: code, dbt project, DAGs, README with setup, every env var and sample outputs.
2. Evidence: `dbt build` log and `run_results.json`; the FR-40 count output; the DQ demonstration
   (green run, then the failing run); the WAP failed-audit demo; budget and runtime tables.
3. Screen recording (≤ 5 min) of the Streamlit app: Pipeline, Live, Data quality, Content calendar,
   Agent history.
4. Agent dry-run fixtures (AG-07).
5. A "Design decisions" README section: Iceberg + WAP, live data in native tables (FR-14), keys,
   time zones, the deferred MCP decision.

## 11. Proposed schedule (from 2026-12-11)

| Phase | Work | Target |
|---|---|---|
| 1 | Repo skeleton, env, Glue namespace confirmed, FR-07 call-cost measurement, start backfill | Dec 12–13 |
| 2 | Daily WAP loader, backfill complete, FR-40 count | Dec 13–15 |
| 3 | dbt staging, snapshots, facts, DQ tests and the quarantine path | Dec 15–17 |
| 4 | Live poller + budget guard | Dec 17–18 |
| 5 | News landing and extraction | Dec 18–19 |
| 6 | Agent (decide MCP here), post queue, fixtures | Dec 19–22 |
| 7 | Streamlit app | Dec 22–24 |
| 8 | Demos, recording, README, buffer | Dec 26 – Jan 2 |

## 12. Open decisions (confirm before or during the phase named)

| # | Decision | Default if not confirmed | Phase |
|---|---|---|---|
| D1 | Glue namespace, S3 prefix and linked database for the capstone (own namespace vs the class-assigned one) | Ask the instructor for a dedicated namespace | 1 |
| D2 | Has any backfill already landed in native Snowflake tables? If so, migrate or re-land into Iceberg | Re-land into Iceberg | 1 |
| D3 | Number of historical seasons | As many as needed to exceed 1M plays with margin, capped by OP-03 | 1 |
| D4 | `HIGH_THRESHOLD` and tier intervals | 10 games; 2 min / 10 min | 4 |
| D5 | MCP server for the agent's tools | **Decided 2026-12-14 (Marc): yes, the agent's tools are an MCP server** | 6 |
| D6 | Alert destination (Slack webhook or other) | Slack incoming webhook | 4 |
