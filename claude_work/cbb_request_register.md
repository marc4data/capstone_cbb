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
| R-004 | **Land raw data in Iceberg on Glue with write-audit-publish; ops logs in Snowflake** | 0 | ❓ 40ca791 only; **no report**. Commit message: "Snowflake visibility of the malex_cbb namespace is still unverified." Verification is part of R-005. |
| R-005 | **Prove the Iceberg landing end to end and have Snowflake read it** | 0 | 🔨 Prompt `prompts/cbb-main-R-005.md`. Also: config `monthly_limit` to 75,000; count the plays already on disk for FR-40. |
| R-006 | **Load the raw files already pulled (seasons 2025 to 2027, `explore/raw`, 685 MB) into Iceberg without new API calls** | 0 | 📋 5,054 backfill calls already spent on 2026-12-12 pulling them, including endpoints the R-002 proposal marks OUT. Scope follows Marc's decision on R-002. |
| R-007 | **dbt staging, snapshots, facts and the quality gate (DQ-01 to DQ-09)** | 0 | 📋 Staging must keep the latest copy per play id (R-003 finding). |
| R-008 | **Adaptive live scoreboard poller with the budget step-down** | 0 | 📋 Live schema still unobserved: probe the scoreboard during a live game first (R-002 finding 6). |
| R-009 | **NCAA.com news landing and fact extraction** | 0 | 📋 |
| R-010 | **Weekly agent, post queue and action log** | 0 | 📋 MCP decision (D5) at the start of this request. |
| R-011 | **Streamlit reviewer app** | 0 | 📋 `app/explore_raw.py` exists as a raw-file browser, not the reviewer app. |
| R-012 | **Demos, evidence, README and screen recording** | 0 | 📋 |
| R-013 | **Correct the CBBD monthly allowance to 75,000 in the spec** | 0 | ✅ Cowork edited REQUIREMENTS.md §7 and CLAUDE.md rule 3 on 2026-12-12, from R-002's `/info` reading. The config value is changed in R-005. |
