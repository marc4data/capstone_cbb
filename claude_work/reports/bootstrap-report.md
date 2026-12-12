# Bootstrap report (no Cowork round id yet; rename when Cowork assigns one)

Requirements touched: NFR-01, NFR-02, OP-01, OP-02, OP-03, OP-04 (library level; no live CBBD calls yet).

## Built
- Git repo on `main`, public: https://github.com/marc4data/capstone_cbb. `.env`, `.envrc`, `.session`, `*.p8`, `profiles.yml` are git-ignored; none tracked.
- Config framework: `.env.example` (names only), local `.env` (git-ignored, non-secret Glue and Snowflake values pre-filled, keys blank), `include/cbb/config.yaml` (budgets, retries, live tiers, lookback, game tz), `include/cbb/config.py`.
- Tooling in `requirements.txt` (Astro image runtime) and `requirements-dev.txt` (pytest, dbt-core 1.12.8, dbt-snowflake 1.12.6, streamlit, pre-commit). Local `.venv` on Python 3.12.3.
- `include/cbb/api`: `client.py` (the only CBBD caller), `calllog.py` (InMemory and Snowflake), `retry.py`, `budget.py`. `sql/01_ops_setup.sql` (ops.api_call_log, ops.pipeline_run_log), NOT yet executed.
- Skeleton folders for dags, dbt (project file + profile example), app, agent fixtures, tests/fixtures.
- Pre-commit hook running `gitleaks protect --staged`.

## Evidence
- `pytest -q`: 25 passed. `dbt build`: not run (no models yet; no Snowflake objects created this round).
- Secret scan watched failing: a staged fake GitHub token was blocked by the hook (`RuleID: github-pat`); log unchanged; file removed. Full-history `gitleaks detect`: no leaks.
- Guards watched failing (staged break, named red test, restored with git checkout, 25 green after):

| Guard | Staged break | Red test |
|---|---|---|
| OP-03 backfill ceiling | ceiling x1000 | test_backfill_stops_when_next_call_passes_ceiling |
| OP-03 monthly hard limit | limit x1000 | test_hard_limit_blocks_everyone |
| OP-02 live cap | cap x1000 | test_live_cap_blocks_only_live |
| OP-02 step-down at 80% | threshold 1.5 | test_tier_steps_down_at_80_percent_and_stops_at_100 |
| OP-04 Retry-After | ignored | test_429_waits_retry_after_then_succeeds |
| OP-04 jitter | removed | test_backoff_is_jittered |
| OP-04 backoff cap | x1000 | test_backoff_doubles_then_caps |
| OP-04 no wait after last attempt | inner check disabled | test_gives_up_after_five_attempts (after adding a sleep-count assertion; it was GREEN before: a real test gap, fixed) |
| OP-01 every attempt logged | log call removed | test_success_is_logged |
| Rule 2 secrets out of the log | scrub disabled | test_secret_never_reaches_the_log |
| Budget checked before each HTTP attempt | check removed | test_budget_block_happens_before_any_http_call |

- One break stays GREEN and is reported, not hidden: raising the `range()` bound of the retry loop (5 to 8 attempts). The inner `attempt == max_attempts` check also enforces the cap, so the two are redundant and the change is not observable.
- A first pass of the staged breaks was wrong: Python reused cached bytecode between rapid edits and three budget breaks all reported the same test. Re-run with `PYTHONDONTWRITEBYTECODE=1`; the table above is from that re-run.

## Not verified
- The CBBD base URL (`https://api.collegebasketballdata.com`) and Bearer auth are from memory, not yet called. Confirm on the first FR-07 call.
- `SnowflakeCallLog` is tested only against a fake connection, not live Snowflake.
- Docker/Astro image has not been built; `astro dev start` not run.

## Findings on REQUIREMENTS.md (reported, spec untouched)
1. FR-33 SCD2 snapshots only record changes between snapshot runs; a one-time backfill gives one version per entity. The "conference change across seasons" acceptance needs history built from the season column or season-by-season snapshot runs.
2. FR-40 (over 1M plays) vs OP-03 (55k backfill ceiling) depends on whether plays are fetched per game or per date. FR-07 decides.
3. FR-11 high tier (every 2 min) can reach about 360 live calls on a busy day, so the 15,000 live cap can be reached in a heavy month; the 4,500 to 9,000 estimate looks low for March.
4. DQ-03 period values and DQ-05 wording ("warn" vs "quarantine at tolerance 0") need confirming against real data and with Marc.

## Open items for Marc
- Fill blanks in `.env`: CBBD_API_KEY, ANTHROPIC_API_KEY, AWS keys, key passphrase, ALERT_WEBHOOK_URL.
- D1 (namespace), D3 (seasons) still open. `.env` assumes class values: DAY1_GLUE / malex.
- Run `sql/01_ops_setup.sql` once the target database is confirmed (currently BOOTCAMP in `.env`).
