# NCAA men's basketball content pipeline

DataExpert.io boot camp capstone. Real NCAA men's basketball data (CollegeBasketballData.com plus NCAA.com news)
lands in Iceberg on AWS Glue, flows through Snowflake and dbt, passes a quality gate and feeds an agent that queues a
weekly series of social posts. A Streamlit app shows the pipeline.

The spec is [REQUIREMENTS.md](REQUIREMENTS.md). Rules for AI assistants are in [CLAUDE.md](CLAUDE.md).

## Quick start

```
# 1. dev tools (tests, dbt, Streamlit): their own venv, NOT .venv (Astro owns that one, see Airflow below)
python3.12 -m venv .venv-dev && . .venv-dev/bin/activate && pip install -r requirements-dev.txt
pre-commit install                      # secret scan on every commit (needs gitleaks: brew install gitleaks)
pytest -q

# 2. secrets and settings
cp .env.example .env                    # then fill it in; .env is git-ignored

# 3. one-time cloud setup (each is idempotent: it only creates what is missing)
python scripts/setup_glue.py            # the Glue namespace for the Iceberg tables (run first)
python scripts/setup_snowflake.py       # ops schema and tables, and the raw Iceberg tables, created from Snowflake

# 4. start Airflow (see below), then unpause cbb_daily in the UI at http://localhost:8081
```

## Airflow: how it runs here

Airflow runs under the **Astro CLI in standalone mode: no Docker**. This project has **its own Airflow instance**, separate
from any other project on the machine (for example `w3d1_airflow`). Separate instances is normal practice: each keeps its own
metadata database, Python environment, secrets and DAGs, so a change or a crash in one never touches the other.

| | This project (capstone) | `w3d1_airflow` (class labs) |
|---|---|---|
| Web UI | http://localhost:**8081** | http://localhost:8080 |
| Task-log port | **8794** (`.env`) | 8793 |
| Metadata database | `.astro/standalone/airflow.db` (this folder) | its own |
| Python environment | `.venv`, built by Astro from `requirements.txt` | its own `.venv` |
| Secrets | this folder's `.env` | its own `.env` |

**Start / stop / check**

```
astro dev start --standalone --port 8081 --no-proxy --no-browser     # start (first start builds .venv: a few minutes)
astro dev ps                                                           # status
astro dev logs -f                                                      # follow the logs
astro dev stop                                                         # stop
```

- Needs the Astro CLI (`brew install astro`) and **`uv`** on the PATH. `uv` installs to `~/.local/bin`; if a fresh terminal
  says "uv not found", add that folder to the PATH.
- `astro dev restart` reloads `.env` after you change it.
- Never use `--docker`. The one-line `Dockerfile` exists only because Astro reads the Airflow version from it, even in standalone mode.
- Two virtual environments, on purpose: **`.venv`** is Astro's (Airflow plus `requirements.txt`); **`.venv-dev`** is yours (pytest, dbt, Streamlit).
  Do not install dev tools into `.venv`. Do not delete `.venv` while something is running from it.
- DAGs start **paused**. Nothing spends API calls until you unpause `cbb_daily`. It is scheduled `@daily` (UTC) and loads the run
  date plus a 3-day look-back.

**Run one date by hand, without the scheduler** (what the tests and demos use). It uses a throwaway Airflow home, so it never
touches the running instance:

```
AIRFLOW_HOME=/tmp/cbb_af AIRFLOW__CORE__LOAD_EXAMPLES=False AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags PYTHONPATH=$PWD/include \
  .venv/bin/airflow dags test cbb_daily 2026-12-10      # with .env loaded; run `airflow db migrate` once first
```

**Where the data and the evidence go**

- Raw files land under `data/landing/` (git-ignored) and are then written to Iceberg tables in Glue (`<namespace>.raw_<dataset>`).
  **Snowflake creates those tables** (`setup_snowflake.py`); PyIceberg writes them with write-audit-publish and the publish task then
  runs `alter iceberg table ... refresh`. Tables created by PyIceberg alone never show up in the Glue-linked Snowflake database.
- Every CBBD call is a row in `<ops schema>.api_call_log`; every run is a row in `<ops schema>.pipeline_run_log`.
  Every Snowflake session, API call and run record carries the same tag `{dag, task, ds, run}`, so one run can be followed
  across all three. The queries are in [sql/observability.sql](sql/observability.sql).
- `CBB_BACKEND=local` switches the call log and run log to local files (no Snowflake needed): handy for tests.

**Troubleshooting**

| Symptom | Cause and fix |
|---|---|
| `uv` is required but was not found | Put `~/.local/bin` on the PATH |
| `error parsing Dockerfile` | The one-line `Dockerfile` is missing: Astro needs it for the Airflow version |
| Port already in use | Another instance holds it. This project uses 8081 and 8794 |
| A task fails with "Set SNOWFLAKE_SCHEMA_OPS in .env", "Programmatic access token is invalid" or an AWS signature error | `.env` is read when Airflow starts, so a change needs a restart. In standalone mode `astro dev stop` fails ("failed to execute cmd") in this setup: stop this project's processes by hand (`pgrep -fl "capstone_cbb/.venv/bin/airflow"`, then `kill` those pids; leave the w3d1 ones alone), delete a stale `.astro/standalone/airflow.pid` if `astro dev start` says it is already running, then start it again with the command above |
| `cbb_daily` refuses to start: "calls left in the shared pool" | The shared CBBD monthly allowance is nearly used up (reserve in `config.yaml`) |

## Settings and secrets

Every variable is listed, with a comment, in [.env.example](.env.example). Thresholds, intervals and budgets are in
[include/cbb/config.yaml](include/cbb/config.yaml), never in code.

| Variable group | Purpose |
|---|---|
| `CBBD_*` | CollegeBasketballData.com key and base URL |
| `ANTHROPIC_*` | Claude API (news extraction, agent) |
| `SNOWFLAKE_*` | account, role, warehouses, key-pair auth, the database and the ops and raw schemas |
| `AWS_*`, `GLUE_*`, `PYICEBERG_*`, `ICEBERG_CATALOG` | Glue catalog, S3 warehouse, namespace and table prefix |
| `AIRFLOW__*` | this instance's task-log port, no example DAGs |
| `CBB_BACKEND`, `CBB_DATA_DIR`, `CBB_LOG_DIR` | local-versus-Snowflake backend and local folders |
| `ALERT_WEBHOOK_URL` | Slack-compatible alert webhook |

## Layout

See the tree in [CLAUDE.md](CLAUDE.md). `dags/` only wires tasks; the logic is in `include/cbb/`; `scripts/` holds one-time setup and the raw-data tools.

## API budget

All CBBD calls go through `include/cbb/api` (logged, budget-guarded, retried). The allowance is shared with the football
project: `GET /info` reports it and consumes no calls. A daily run refuses to start when the pool is nearly empty.

## Measured numbers (to be filled with real measurements)

- FR-07 call cost of one season: _not measured yet_
- FR-40 `fct_plays` count: _not measured yet_
- OP-14 runtime and credits: _not measured yet_

## Design decisions

_To be written as each decision is made (Iceberg + WAP, live data in native tables FR-14, keys FR-31, time zones FR-32,
the deferred MCP decision D5). Decided so far:_

- **Raw tables: one per dataset, own schema and partitions (FR-02, FR-03).** Each table has typed columns (`season`, `game_date` or `week`, the natural key), the FR-02 envelope and `record_json` (the record as returned, nested objects included). Partitions: games, box scores and plays by `season` + `game_date`; rankings by `season` + `week`; player season stats, adjusted ratings and teams by `season`; conferences, conference history and play types unpartitioned. One definition (`include/cbb/iceberg/datasets.py`) drives both PyIceberg and the Snowflake DDL. Betting `lines` (one row per game, the sportsbooks' spreads and totals inside `record_json`) are loaded again (R-025, reversing R-016): raw line data is in scope, betting models are not.
- **`game_date` is the UTC date of the game's start timestamp** (`startDate` / `gameStartDate`, which the API returns in UTC), not the date a file was requested for and not a local date. Reason: times stay in UTC (FR-32), so one game has one `game_date` whichever way it was fetched; US/Eastern game-local dates and the weekend logic are derived in dbt. It also settles the repeated plays: `plays/date` returns a game with an unknown start time for its own date and the day before, so the same play id arrives in two files, but both copies carry the same `game_date` and land in the same partition, where they collapse to one row per play id (the latest `_loaded_at_utc`). The collapsed count is reported on every load. A load replaces a window of dates; rows the API returned for a date outside the window (the next day's unknown-tip-off games) are dropped and counted, because that day's own load brings them.
- **Snowflake creates every raw table; PyIceberg only writes to it.** Tables PyIceberg creates in Glue never appear in the linked database (R-005). `wap.stage` refuses to create a table and says to run `scripts/setup_snowflake.py`.
- **The branch audit checks the data (FR-06).** It reads the staged branch and fails, by name, on `row_count`, `null_key`, `duplicate_key`, `null_record` and `empty_game_day` (plays and box scores must have rows on every date in the load that has a completed game). Dates with no completed game, such as the empty future-dated files, pass.
- **Publish and refresh are per table (R-017).** `publish_all` moves `main` table by table and then refreshes each table in Snowflake, so a failure partway can leave some tables published and refreshed for a date while others are not. Reruns are safe: a published table returns `already`, and refresh is idempotent. Accepted for the capstone.
- **Bulk load units.** One dataset and season (games, box scores, rankings, season-level datasets), one calendar month of game dates for plays (a season of plays is about 3 million rows), or `all` for reference data. A checkpoint row in `ops.iceberg_load_checkpoint` records each finished unit; a rerun skips finished units (`python scripts/load_raw.py`, `--dry-run` shows the plan).
- **API caps count rows.** games/teams and games/players stop at 3,000 and 1,000 rows (two per game), so windows split until nothing is cut off.
- **Own Airflow instance** per project, standalone mode, own ports (above).
