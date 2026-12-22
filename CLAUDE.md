# CLAUDE.md — NCAA Men's Basketball Content Pipeline (capstone)

Rules for AI assistants working in this repository. Read this file and `REQUIREMENTS.md` before any
change. `REQUIREMENTS.md` is the spec; requirement ids (`FR-`, `DQ-`, `AG-`, `OP-`, `NFR-`) are how work
is referenced in commits, prompts and reports.

## What this project is

Real NCAA men's basketball data (CollegeBasketballData.com API + NCAA.com news) lands in Iceberg on AWS
Glue, flows through Snowflake and dbt, passes a quality gate, and feeds an agent that queues a weekly
series of social posts. A Streamlit app shows pipeline status, live scores, data quality and the
agent's history. DataExpert.io boot camp capstone; deadline 2027-01-04 11:59 PM PT.

## Stack

- Python 3.12 (pinned), PyIceberg with the Glue catalog (pinned to the class repo's commit), `requests`
- AWS Glue + S3 for Iceberg; Snowflake reads it through the database linked to `GLUE_ICEBERG_INT`
- Snowflake + dbt Core (dbt-snowflake), key-pair auth, profile in git-ignored `profiles.yml`
- Airflow under the Astro CLI in **standalone mode (no Docker)** for every schedule
- direnv `.envrc` for non-secret environment, `.env` (git-ignored) for secrets, following `w3d1_airflow`
- Claude API (class credential) for news extraction and the agent
- Streamlit for the app

## Repository layout

```
dags/                 Airflow DAGs (cbb_backfill, cbb_daily, cbb_live_scores, cbb_news_daily,
                      cbb_weekly_agent, cbb_daily_agent, cbb_movers_agent, cbb_rankings_weekly, cbb_saturday_live, cbb_publish,
                      cbb_iceberg_maintenance)
include/cbb/          Python package imported by DAGs and scripts
  api/                CBBD client: retries, call logging, budget guard
  iceberg/            PyIceberg writers, WAP (branch, audit, publish), maintenance
  live/               live-game count, polling tiers, snapshot append + MERGE
  news/               NCAA.com landing, checksum, extraction
  agent/              series rules, LLM calls, footnote validator, queue + log writers
dbt/                  dbt project: models/staging, models/marts, models/content, snapshots, tests
app/                  Streamlit app (streamlit_app.py + pages/)
sql/                  one-time Snowflake setup (warehouses, ops schema, grants)
tests/                pytest; tests/fixtures/ holds frozen REAL samples
claude_work/          register, prompts and reports for rounds (see Round contract)
```

## Commands

Run from the repo root.

Airflow runs in Astro standalone mode, not Docker. It runs beside the `w3d1_airflow` instance, so it uses its own
ports and its own metadata DB (`.astro/standalone/airflow.db`). Start it, verified 2026-12-11 (needs `uv` on PATH,
i.e. `~/.local/bin`; the UI is http://localhost:8081):

```
astro dev start --standalone --port 8081 --no-proxy --no-browser
```

Stop it with `astro dev stop`. Never use `--docker`. The project keeps a one-line `Dockerfile` only because Astro
reads the Airflow version from it, even in standalone mode. Dev tools (pytest, dbt, Streamlit) live in `.venv-dev`;
`.venv` belongs to Astro and holds Airflow.

Python tests:

```
pytest -q
```

dbt build (from the dbt folder):

```
cd dbt && dbt build
```

Streamlit app:

```
streamlit run app/streamlit_app.py
```

## Rules that are not negotiable

1. **Real data only.** Never generate synthetic rows for RAW or marts. Test fixtures are frozen real
   API responses in `tests/fixtures/`, named as fixtures.
2. **Secrets never leave `.env`.** No keys, PATs or tokens in code, DAG run config, Snowflake tables,
   logs or reports. Read them from the environment. If a secret appears in a diff, stop and say so.
3. **Respect the API budget.** Every CBBD call goes through `include/cbb/api` so it is logged
   (`ops.api_call_log`) and checked against the budget guard (OP-01 to OP-03). No direct `requests`
   calls to CBBD anywhere else. Never run the full backfill without first measuring the call cost
   (FR-07) and stating the projected total. The 75,000 monthly calls (per `GET /info`) are shared with the football
   project.
4. **No full refresh by accident.** Incremental facts refuse `--full-refresh` unless
   `--vars '{allow_full_refresh: true}'` is passed (FR-38). Never pass it without being asked.
5. **The agent reads validated marts only.** Nothing in `include/cbb/agent` may query RAW, staging or an
   unvalidated fact. Every number in post copy must have a footnote row (AG-04).
6. **UTC everywhere.** Stored timestamps are UTC and end in `_utc`. Local-time logic ("weekend",
   "Monday") lives in one dbt macro.
7. **Stable ids, never names,** as keys across seasons (FR-31).
8. **Live data never overwrites official results** (FR-13).
9. **Do not change `REQUIREMENTS.md` to fit the code.** A requirement that cannot be built as written is
   a finding to report, with the reason, not something to route around.

## Conventions

- dbt: `stg_` → `fct_` / `dim_` → content marts `mart_`. Incremental facts declare `unique_key`,
  `incremental_strategy='merge'` and an `is_incremental()` window on `game_date`.
- Iceberg tables: lower-case names, one per CBBD endpoint, partitioned per FR-03; daily writes go
  through WAP (FR-06).
- Every raw row carries `_loaded_at_utc`, `_run_id`, `_source_endpoint`, `_request_params`.
- Ops tables live in the `ops` schema: `api_call_log`, `pipeline_run_log`, `post_queue`,
  `agent_action_log`.
- Config (thresholds, intervals, rules, budgets) lives in `include/cbb/config.yaml`, not in code.
- **Airflow logging follows `REQUIREMENTS.md` §8.1 (OP-20 to OP-27), modelled on
  `../w3d1_airflow/dags/dataexpert_course_search_pipeline.py`.** Read that file and its helpers in
  `../w3d1_airflow/dags/dataexpert_day2/` before writing or changing any DAG. In short: every Snowflake
  connection sets the JSON `QUERY_TAG` (dag, task, ds, run); tasks return small JSON summaries; every
  DAG ends with an idempotent `record_run` into `ops.pipeline_run_log`; work outside Snowflake (API
  calls, Iceberg writes) is logged with the same four fields; DAG files only wire tasks.
- Commit messages start with the requirement id(s): `FR-06: WAP audit on daily load`.

- **Estimating a round's run time** (R-036): estimate from the measured clock lines of earlier rounds, not from
  the size of the prompt. Measured so far: code, dbt and config rounds with no long job take 10–25 minutes
  (R-020 23 min, R-030 13, R-033 10); rounds whose body is a large load or a first full build take hours (R-006
  5:32, R-007 6:17). Give the estimate by type and name the long job if there is one.

## Definition of done (every round)

1. The requirement's acceptance criterion in `REQUIREMENTS.md` is met and shown with evidence: a
   command and its actual output, a row count or a run id. Not "should work".
2. `pytest -q` and `dbt build` are green.
3. **Every new guard is watched failing.** Stage a break, name the test or audit that went red, then
   restore. A guard nobody has seen fail is not evidence. If the staged break comes back green, that
   is the finding: report it.
4. Measurements say what was actually measured (which table or view, which command). Never carry a
   number forward from an earlier round without re-measuring it.
5. The report is written to `claude_work/reports/<id>-report.md`, and its last line is the same measured clock line as
   the reply.

## Output formatting for Marc

- Code blocks contain only runnable lines. Context, labels and explanations go above the block, never
  inside the fence: he copies what is in the fence.
- No blank lines inside a block meant for a terminal.
- Every command names the window or session it runs in.

## Round contract

> **Status: abbreviation and repo root confirmed by Marc, 2026-12-11.**

| | |
|---|---|
| **Abbreviation** | `cbb` (College BasketBall). It appears in round ids (`cbb-main-R-001`), the register filename and the closing table headers. |
| **Sessions** | `main` for the primary checkout; `wta`, `wtb`, … for worktrees as they are opened. Each checkout holds an untracked `.session` file naming itself. |
| **Register** | `claude_work/cbb_request_register.md` (Cowork owns it) |
| **Prompts / reports** | `claude_work/prompts/<id>.md` · `claude_work/reports/<id>-report.md` |
| **Id shape** | `cbb-<session>-R-###`; short form `R-###`. Cowork assigns numbers; sessions never mint their own. |
| **Repo root** | `/Users/marcalexander/automagical/bootcamp_ai_engr/capstone_cbb` (Cowork reaches it through the device bridge) |
| **Prompt availability** | A prompt is available only once committed (`git ls-files`), unless this contract later says otherwise. |
| **Cowork → Code spelling** | `/anthropic-skills:project-round-close cbb-<session>-R-###` (Marc's stated form; confirm on first use) |
| **Handoff cell format** | Both directions: line 1 is the command alone, nothing before or after it; line 2 is a commented one-liner naming the work, `# R-### — <what the round does>`. A Cowork → Code cell (`/anthropic-skills:project-round-close`) adds the start time and the estimated runtime to that comment line: `# R-### — <what the round does> · Start YYYY-MM-DD H:MM PM · est 60–120 min`. No other text in the cell. |

**Every round reply in Claude Code ends, every time (including a round that stops or is blocked),
with these three things in this order:**

1. A hyperlink confirming the report file was written.
2. The fenced handoff cell to paste into Cowork: the command alone on line 1 (full id, no slash, no prefix), then a
   commented one-liner naming the work:

```
project-round-close cbb-<session>-R-###
# R-### — <one line: what the round did>
```

3. The clock line, measured rather than estimated, local time, as the last line:
   `**Start YYYY-MM-DD H:MM AM / End H:MM PM : MM:SS**`
   Elapsed is `MM:SS` under an hour and `H:MM:SS` from an hour on (`5:32:13`, never `332:13`).

A round whose body is a long live job (for example the backfill) says so when it cannot close: one
progress line, what it is blocked on, what is already proven, and no handoff cell yet.

## Known traps

- **The Airflow instance reads `.env` only when it starts.** A task that needs a new variable fails until the instance is
  restarted. `astro dev stop` fails in standalone mode here: stop this project's own `capstone_cbb/.venv/bin/airflow`
  processes by pid, remove `.astro/standalone/airflow.pid`, then run the start command (README troubleshooting).
- **`cbb_daily` is unpaused** since 2026-12-14. Every scheduled run spends about 13 CBBD calls. Pause it before any change
  that could break it mid-run, and say so in the report.
- **A scheduled run's `ds` is the run day** (Airflow 3 cron timetable): the 12:00 UTC run of 2026-12-15 has ds 2026-12-15
  (R-043; 4 AM Pacific in winter). `cbb_daily_agent` (digest, Friday slate) starts from that run's success, and its run date is the day it starts. `cbb_weekly_agent`
  starts only from `cbb_week_loaded`, which the Sunday run alone updates (R-052).
- **`cbb_publish` is the only thing that posts, and `publish.live` is its switch** (R-057, `false` until Marc flips it). It hands
  approved posts to `../social_publisher`; the capstone never holds an X token. Never set `publish.live: true` or run a live
  `publish-external` from a session.
- **Changing a cron can fire a run at once:** with `catchup=False` Airflow runs the latest slot that already passed. Pause
  the DAG first, and count the CBBD calls.

- **Astro standalone and the metadata DB.** In the class labs, the running standalone instance wrote
  its metadata DB under `w2d1_airflow/.astro/standalone/airflow.db` instead of the project's own
  folder. Before starting this project's Airflow, check which standalone instance is running and where
  its `airflow.db` lives; confirm this project's DAGs are the ones loaded.
- `QUERY_HISTORY` only shows Snowflake queries from the last 7 days, and credits are not visible to
  `ALL_USERS_ROLE`. Do not claim credit attribution from it.

- The PyIceberg pin comes from a GitHub commit, not PyPI (needed for `fast_forward_branch` in WAP);
  `pyarrow<26` because Astro Runtime pins NumPy 1.x. Do not "upgrade" either without being asked.
- Glue schema and table names are lower case; the linked Snowflake database name is upper case unless
  quoted.
- Use one writer per Iceberg table.
- CBBD offers no live play-by-play at useful cadence: live work is scoreboard only.
