# cbb request register

Owned by Cowork. One row per request Marc has made. Status icons: ✅ landed (Marc has seen it working) ·
🔨 in flight · 📋 queued · ⏸️ parked · 💭 deferred · ❓ unverified (reported built, not yet confirmed) ·
⚠️ dropped. **Rounds** counts feedback passes survived without landing; 3+ is a tracking failure.

Requests R-001 to R-004 were built on 2026-12-11/12 before this register existed. Their reports use
descriptive names (`bootstrap-report.md`, `api-exploration-report.md`,
`milestone-1-daily-ingestion-report.md`); R-004 has no report.

## Session: main

| ID | Request | Rounds | Notes |
|---|---|---|---|
| R-001 | **Repo skeleton, config, API client with call log, budget guard and retries** | 0 | ❓ Commits c58804a, fe9af98, ded9758; `bootstrap-report.md`. OP-01 to OP-04, NFR-01, NFR-02. |
| R-002 | **Explore every CBBD endpoint once and propose a scope** | 0 | ❓ c286fd1; `api-exploration-report.md`. Measured: `plays/date` ≈ 150 calls a season vs 5,000+ per game; `/info` says the limit is **75,000**, shared pool, resets 2027-01-01. Scope proposal (CORE / SHOULD / MAY / OUT) awaits Marc. |
| R-003 | **Daily ingestion DAG that follows the course-search logging standard** | 0 | ❓ 73fbe5d, 6db6dc4, ec2b5c8; `milestone-1-daily-ingestion-report.md`. `airflow dags test cbb_daily 2026-12-10` reported green: 143 games, 89,905 plays, 10 API calls, 54 tests passed. Found: unknown-tipoff games repeat their plays on the previous date (23,552 repeats). Astro standalone runs on port 8081, command verified. |
| R-004 | **Land raw data in Iceberg on Glue with write-audit-publish; ops logs in Snowflake** | 0 | ❓ 40ca791. R-005 report (7390961): two `cbb_daily` runs for 2026-12-10 green on the Snowflake backend; 7 tables in `malex_cbb`; one run-log row after the rerun; a branch altered after staging is rejected with `main` unchanged. Gaps split out as R-014 (audit) and R-015 (partitions). Cowork has not observed the Glue tables directly. |
| R-005 | **Prove the Iceberg landing end to end and have Snowflake read it** | 1 | ⏸️ Landing proven (report `cbb-main-R-005-report.md`, 7390961). **Snowflake read blocked:** schema `DAY1_GLUE."malex_cbb"` is visible to ALL_USERS_ROLE but lists 0 tables; `select` fails with 002003. Waiting on the instructor (request text in the report, task 5). `monthly_limit` 75,000 confirmed in config by Cowork. FR-40: one season is enough. Cowork re-measured season 2025: 1,029,212 rows / 839,382 distinct, matching the report, **but those files stop at 2024-12-31 (57 of about 150 days): season 2025 is partial.** Season 2026 is complete (150 non-empty dates, 2,911,100 distinct plays). Report finding 6 is stale (REQUIREMENTS.md already said 75,000). Round took about 15 min against a 60–120 min estimate. |
| R-006 | **Load the raw files already pulled (seasons 2025 to 2027, `explore/raw`, 685 MB) into Iceberg without new API calls** | 0 | 🔨 Prompt `prompts/cbb-main-R-006.md`, with R-014 and R-015 done first. 5,054 backfill calls were spent on 2026-12-12 pulling these, including endpoints R-002 marks OUT. Defaults until Marc decides: CORE + SHOULD endpoints; seasons 2026 and 2027; partial season 2025 left on disk. |
| R-007 | **dbt staging, snapshots, facts and the quality gate (DQ-01 to DQ-09)** | 0 | 📋 Staging must keep the latest copy per play id (R-003 finding). |
| R-008 | **Adaptive live scoreboard poller with the budget step-down** | 0 | 📋 Live schema still unobserved: probe the scoreboard during a live game first (R-002 finding 6). |
| R-009 | **NCAA.com news landing and fact extraction** | 0 | 📋 |
| R-010 | **Weekly agent, post queue and action log** | 0 | 📋 MCP decision (D5) at the start of this request. |
| R-011 | **Streamlit reviewer app** | 0 | 📋 `app/explore_raw.py` exists as a raw-file browser, not the reviewer app. |
| R-012 | **Demos, evidence, README and screen recording** | 0 | 📋 |
| R-013 | **Correct the CBBD monthly allowance to 75,000 in the spec** | 0 | ✅ Cowork edited REQUIREMENTS.md §7 and CLAUDE.md rule 3 on 2026-12-12, from R-002's `/info` reading. The config value is changed in R-005. |
| R-014 | **The Iceberg branch audit must check keys and empty game days, not only its own row count (FR-06)** | 0 | 🔨 In `prompts/cbb-main-R-006.md`. R-005 finding 1: a duplicate key reached the audit green (case B); `wap.audit` checks staged count, null `record_json` and date only (Cowork read `include/cbb/iceberg/wap.py` lines 91–106). |
| R-015 | **Partition the raw tables by season and game date (rankings by season and week), per FR-03** | 0 | 🔨 In `prompts/cbb-main-R-006.md`. R-005 finding 2: every table is partitioned by `ds` only. |
| R-016 | **Betting lines are ingested daily although betting is out of scope** | 0 | 📋 `lines` is in `config.yaml` daily datasets (line 28). Follows Marc's endpoint-scope decision. |
