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
| R-004 | **Land raw data in Iceberg on Glue with write-audit-publish; ops logs in Snowflake** | 0 | ✅ 40ca791, 7390961, c1c0107. Landing, write-audit-publish (WAP) and the ops logs proven in R-005; Snowflake reads the tables since c1c0107 (counts in R-005). Gaps split out as R-014 (audit), R-015 (partitions), R-017 (non-atomic publish). |
| R-005 | **Prove the Iceberg landing end to end and have Snowflake read it** | 1 | ✅ c1c0107, report addendum. **Rule found: Snowflake must create each raw table** (`create iceberg table` with columns, via `scripts/setup_snowflake.py` and `include/cbb/iceberg/ddl.py`). PyIceberg-created tables never appear in `DAY1_GLUE`. PyIceberg stays the writer; Snowflake sees a publish only after `alter iceberg table … refresh`, which `publish_all` now runs. FR-01: PyIceberg `main` vs Snowflake `count(*)` equal for all seven tables after `cbb_daily` 2026-12-10 (143, 143, 284, 284, 143, 89,905, 483); Marc saw them. D1 decided: namespace `malex_cbb` in `DAY1_GLUE`. **The instructor request in the report is obsolete: do not send.** 30 API calls over the round; 72 tests reported, 6 staged breaks red on the refresh code (Cowork did not rerun the tests). Season 2025 on disk is partial (57 of about 150 days, last 2024-12-31); 2026 complete. |
| R-006 | **Load the raw files already pulled (seasons 2025 to 2027, `explore/raw`, 685 MB) into Iceberg without new API calls** | 0 | 🔨 Prompt `prompts/cbb-main-R-006.md`, rewritten 2026-12-13 for the Snowflake-creates-tables rule (c1c0107). Order: R-015 throwaway partition test, then per-dataset schemas, a guard so staging never creates a table, R-014, then the load with refresh. Defaults until Marc decides: CORE + SHOULD endpoints; seasons 2026 and 2027; partial season 2025 left on disk; betting lines dropped (R-016). 5,054 backfill calls were spent on 2026-12-12 pulling these files. |
| R-007 | **dbt staging, snapshots, facts and the quality gate (DQ-01 to DQ-09)** | 0 | 📋 Staging must keep the latest copy per play id (R-003 finding). |
| R-008 | **Adaptive live scoreboard poller with the budget step-down** | 0 | 📋 Live schema still unobserved: probe the scoreboard during a live game first (R-002 finding 6). |
| R-009 | **NCAA.com news landing and fact extraction** | 0 | 📋 |
| R-010 | **Weekly agent, post queue and action log** | 0 | 📋 MCP decision (D5) at the start of this request. |
| R-011 | **Streamlit reviewer app** | 0 | 📋 `app/explore_raw.py` exists as a raw-file browser, not the reviewer app. |
| R-012 | **Demos, evidence, README and screen recording** | 0 | 📋 |
| R-013 | **Correct the CBBD monthly allowance to 75,000 in the spec** | 0 | ✅ Cowork edited REQUIREMENTS.md §7 and CLAUDE.md rule 3 on 2026-12-12, from R-002's `/info` reading. The config value is changed in R-005. |
| R-014 | **The Iceberg branch audit must check keys and empty game days, not only its own row count (FR-06)** | 0 | 🔨 In `prompts/cbb-main-R-006.md`. R-005 finding 1: a duplicate key reached the audit green (case B); `wap.audit` checks staged count, null `record_json` and date only. The empty-game-day check must ignore dates with no completed games, or the zero-row future files (R-018) go red. |
| R-015 | **Partition the raw tables by season and game date (rankings by season and week), per FR-03** | 0 | 🔨 In `prompts/cbb-main-R-006.md`. Every table is partitioned by `ds` only, from one shared `wap.SCHEMA` / `wap.PARTITION`. Since c1c0107 the partition is in the Snowflake DDL, so a change means new per-dataset schemas, drop in Glue, recreate via `setup_snowflake.py`. Unproven: Snowflake `partition by (season, game_date)` DDL, and `stage`'s `overwrite_filter` partition replace under that spec. Test both on a throwaway table first. |
| R-016 | **Betting lines are ingested daily although betting is out of scope** | 0 | 🔨 In `prompts/cbb-main-R-006.md` (scope default). `lines` is in `config.yaml` daily datasets (line 28). Follows Marc's endpoint-scope decision. |
| R-017 | **Publishing is not atomic across tables: a failure partway leaves some tables published (and refreshed) for a date** | 0 | 📋 Decision (Cowork): accept for the capstone and document it in the README design decisions (R-006 task 8). Reruns are safe: published tables return `already` and refresh is idempotent. |
| R-018 | **Play files dated after the pull (2026-12-13 to 2027-03-08) — real data or not?** | 0 | ✅ Cowork measured 2026-12-13: all 84 of them have **0 rows**. Season 2027 has 126 files, 42 non-empty, last non-empty 2026-12-12; the pull walked the season calendar to its end. Not data. The loader must skip them and the R-014 empty-day check must not fail on them. |
| R-019 | **Observability queries are slow (about 50 s each) and query 1 merges two runs of the same date** | 0 | 💭 Minor; deferred until the app's Pipeline page needs them (R-011). |
