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
```

**Restart** (to reload `.env`, or after `uv`/requirements changes). `astro dev stop` and `astro dev restart` fail in
standalone mode here ("failed to execute cmd"), and a restart would drop the `--port 8081` flag. Stop this project's
processes by path instead, then start again:

```
pgrep -fl "capstone_cbb/.venv/bin/airflow"                             # this project's processes only (not w3d1)
pkill -f "capstone_cbb/.venv/bin/airflow"                              # stop them
rm -f .astro/standalone/airflow.pid                                    # stale pid file blocks the next start
astro dev start --standalone --port 8081 --no-proxy --no-browser     # start on 8081, reading .env
```

Shortcut: `tb af-restart` from the toolbox runs the same sequence for the project in the current folder (port from
`AIRFLOW_PORT` in `.envrc`).

- Needs the Astro CLI (`brew install astro`) and **`uv`** on the PATH. `uv` installs to `~/.local/bin`; if a fresh terminal
  says "uv not found", add that folder to the PATH.
- `.env` is read only when Airflow starts, so a change to it needs the restart above.
- Never use `--docker`. The one-line `Dockerfile` exists only because Astro reads the Airflow version from it, even in standalone mode.
- Two virtual environments, on purpose: **`.venv`** is Astro's (Airflow plus `requirements.txt`); **`.venv-dev`** is yours (pytest, dbt, Streamlit).
  Do not install dev tools into `.venv`. Do not delete `.venv` while something is running from it.
- DAGs start **paused**. Nothing spends API calls until you unpause `cbb_daily`. It runs at **12:00 UTC** (`daily.schedule_cron`: 4 AM Pacific
  in winter, 5 AM in summer), after the night's games, and loads the run date plus a 3-day look-back. The run of 12-15 has
  `ds` 12-15 and covers 12-12 to 12-15, plus 7 days forward.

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
| `airflow dags list` shows a DAG more than once | Airflow 3.1.5 prints one line per stored DAG version; the UI shows each once. `airflow dags list --local` reads the files and does too |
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
- FR-40 `fct_plays` (R-007, 2026-12-14): `select count(*), count(distinct play_id), min(game_date), max(game_date) from STUDENT_MALEX_CBB_MARTS.fct_plays` returned `4015494 | 4015494 | 2025-11-03 | 2026-12-14`.
- FR-35 `SYSTEM$CLUSTERING_INFORMATION('...fct_plays', '(season, game_date)')`: `LINEAR(season, game_date)`, 11 partitions, average_overlaps 1.8182, average_depth 2.0909, no errors.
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

## dbt (R-007)

- **Run it** (from `.venv-dev`, `.env` loaded): `cd dbt && dbt build --exclude-resource-type test`, then `dbt test --exclude-resource-type unit_test`. `cbb_daily` runs the same three steps (`source freshness`, build, test) with the run tag as the Snowflake `query_tag`. Hand runs are tagged `dag=manual`.
- **Schemas, one per layer, in `BOOTCAMP` (names in `.env` as `DBT_SCHEMA_*`, not in code):** `STUDENT_MALEX_CBB_STG` (staging views), `_SNAP` (snapshots), `_MARTS` (facts, dims, validated mart), `_QUARANTINE` (quarantine model and stored test failures). One per layer keeps grants and clean-up simple, and the `STUDENT_MALEX_CBB_` prefix keeps them apart from the other students in the shared database.
- **Why tests run after the build.** dbt skips everything downstream of a model whose test fails. The validated mart must still be built, without the quarantined games, so `dbt build` excludes data tests and `dbt test` runs last. Quarantine is computed by `quarantine_games` from the same rule macros (`macros/dq_rules.sql`) that the tests use.
- **What fails the daily task:** an error-level test (keys, relationships, accepted values), a failed model or unit test, a source freshness error, or more than `dq.max_quarantined_share_pct` (2%) of games quarantined. The box-score sum, plausible score/minutes and final-without-box-score tests are `warn`: they quarantine the game (see `quarantine_games`) but do not stop the run, because the real data already has 18 such games.
- **Keys (FR-31).** Every key is a CBBD id (`game_id`, `team_id`, `athlete_id`, `play_id`), never a name. A renamed team keeps its `team_id` and `snap_team` keeps the old name with `valid_from` / `valid_to`. A transfer is a new `team_id` on the same `athlete_id` (`snap_player`, and `stg_cbbd__player_seasons` has one row per season and team). Two players with one name differ by `athlete_id`. A discontinued team stays in `stg_cbbd__conference_teams` (start/end season) and in old games. Opponents outside Division I are not in `teams`: their games stay in `fct_game` with `home_is_d1` or `away_is_d1` false; a game with no known team on either side is quarantined (`game_without_known_team`).
- **Time (FR-32).** `stg_cbbd__games` has `tipoff_utc`, `local_tz` (`US/Eastern`, `dbt_project.yml` var, checked against `config.yaml` by a test), `tipoff_local` and `game_date_local`, all from `macros/time.sql`. Example: game 376242 tips off 2026-12-31 01:00 UTC, which is 2026-12-30 8:00 PM local.
- **Game kinds.** The API gives `STD` / `TRNMNT` plus a season type; `TRNMNT` covers conference tournaments and early-season events alike, so the kinds are `regular`, `tournament`, `postseason`, `exhibition` (none in the data yet).
- **Snapshots (FR-33, R-020 finding 5).** `snap_team`, `snap_player` and `snap_player_season` (SCD2, check strategy). `dim_team` and `dim_player` expose them as `valid_from` / `valid_to`; `dim_team_season` lists a team's conference per season (27 teams changed conference between the 2026 and 2027 seasons).
- **Full refresh (FR-38).** `dbt run --select fct_plays --full-refresh` fails with "Refusing --full-refresh ... Pass --vars '{allow_full_refresh: true}'".
- **Quality-gate demonstration.** Run against scratch copies of `raw_games_players` (never the real raw tables) with `--vars '{scratch_tables: [games_players]}'` and `DBT_SCHEMA_*` pointed at scratch schemas. See the R-007 report.

### dbt naming and lineage (R-033)

- **Naming follows dbt Labs' "How we structure / style our dbt projects".** The dbt source is the source system, `cbbd`. Staging models are `stg_cbbd__<entity plural>`: a double underscore between the source system and the entity, one model per source table (`stg_cbbd__games`, `stg_cbbd__team_games`, `stg_cbbd__player_games`, `stg_cbbd__plays`, `stg_cbbd__lines`, `stg_cbbd__broadcasts`, `stg_cbbd__rankings`, `stg_cbbd__teams`, `stg_cbbd__player_seasons`, `stg_cbbd__adjusted_ratings`, `stg_cbbd__conferences`, `stg_cbbd__conference_teams`, `stg_cbbd__play_types`), in `dbt/models/staging/cbbd/` with `_cbbd__sources.yml` and `_cbbd__models.yml`. Intermediate models are `int_<entity>s_<verb>s` (`int_box_score_deltas`, `int_player_games_z_scored`). Marts keep `fct_` and `dim_`, and `mart_` for the validated and content marts: dbt Labs' guide names the mart layer by business entity, and the `fct_`/`dim_` prefix is the dimensional-model form of the same rule. The snapshots keep their names (`snap_team`, `snap_player`, `snap_player_season`): a new snapshot name would start an empty history.
- **Open the lineage graph** (from `.venv-dev`, `.env` loaded): `cd dbt && dbt docs generate && dbt docs serve --port 8082`, then http://localhost:8082 (8081 is Airflow). Click a model and use the lineage button, or open the graph and select `+fct_plays+`.
- **One model's upstream and downstream from the command line:** `cd dbt && dbt ls --select +fct_plays+` (everything it reads and everything that reads it, tests included); `--select +fct_plays` for upstream only, `--select fct_plays+` for downstream only, `--resource-type model` to leave out the tests.

### Content marts (R-030)

`dbt/models/content/`: `mart_upcoming_games` (next 7 days, `matchup_score`), `mart_weekend_slate` (coming Friday to Sunday in `game_tz`, top 10), `mart_stat_leaders` (season-to-date per-game leaders), `mart_standout_games` (up to 10 player games a week with 20 or more points and a points z-score of 2.5 or more against the player's season average as of that game, after at least 5 earlier games, and team upsets), `mart_ranking_movers` (latest AP and Coaches poll against the one before; `dim_ranking_calendar` holds poll dates, `ranking_week_start` and the days since the previous poll). Every rule threshold is in `include/cbb/config.yaml` under `content:` and reaches dbt as the var `content` (a test keeps the two equal). Content marts read only `mart_validated_games`, `mart_validated_player_games`, `mart_validated_team_games`, dimensions and reference staging; `tests/test_content_lineage.py` reads `dbt/target/manifest.json` (run `dbt parse` first) and fails if one reaches a fact any other way. R-031 default: games against a non-Division I opponent stay on the schedule and in totals but are left out of stat leaders and standouts (`content.include_non_d1: false`).

## The reviewer app (R-011)

Start it from the repo root (window: any terminal in this checkout). It uses port 8601, clear of Airflow 8081, the class Airflow 8080 and dbt docs 8082. Snowflake credentials come from `.env`; the app reads Snowflake as `dag=app`, `task=<page>`.

```
PYTHONPATH=include .venv-dev/bin/streamlit run app/streamlit_app.py --server.port 8601
```

| Page | What it shows |
|---|---|
| Home | Latest `cbb_daily` run, posts waiting for review, validated and quarantined game counts, links |
| Pipeline | Load history from `ops.pipeline_run_log`, next run due (UTC and Pacific), the FR-40 `fct_plays` count with its query, CBBD calls this month by day and caller against the 75,000 pool, freshness of every raw table |
| Live | Placeholder: the live poller is R-008 and is not built, so nothing is shown |
| Data quality | Total, validated and quarantined games, latest dbt test counts and warnings, every quarantined game with its rule and numbers; filters for season, conference, team, date range |
| Content calendar | Queued posts, newest first, filters for series, week, status, season, date range, text; each post shows text, length, graphics, footnotes, action-log evidence, and Approve and Reject (a reason is required to reject) |
| Agent history | `ops.agent_action_log`, newest first, paginated, filters for series, outcome, date range |

Approve and Reject run `cbb.review.review_post`, the same function as `scripts/review_post.py`. A post that is not `ready_for_review` cannot be reviewed again, and a rejection frees the series' weekly slot. Everything else in the app is read-only. Query results are cached for 1 minute (15 for the slow ones); the sidebar has a Refresh button. Screenshots of every page with real data are in `docs/screens/`.

## The weekly agent and its MCP server (R-010)

`include/cbb/mcp/` is an MCP server over stdio with four tools: `gate_status`, `get_candidates`, `queue_post` and `log_action`.
It reads the content marts (and, for the hourly Saturday post, `ops.saturday_games`) and `ops.pipeline_run_log`, takes no SQL or
table name, and writes only `ops.post_queue` and `ops.agent_action_log`. `include/cbb/agent/` is the agent that uses it. Every agent
DAG is **paused** until unpaused, because every run spends the class Claude credential. Nothing is posted to any platform.

### The basketball week (R-052 to R-055)

Games run in a weekly cycle that ends on Saturday (more than twice the games of any other day), so the posts follow it. Days are
Pacific; the UTC time is the DAG's own schedule. Each series is configured under `agent.series` in `include/cbb/config.yaml`
(`trigger`, `day`, `period`); the old `series_days_utc` is gone.

| Series | When | Started by | DAG | Covers |
|---|---|---|---|---|
| `upcoming`, `standouts`, `leaders` | Sunday, after the 4 AM load (12:00 UTC) | asset `cbb_week_loaded` | `cbb_weekly_agent` | the game week that ended with Saturday |
| `slate` | Friday, after the 4 AM load | asset `cbb_daily_loaded` | `cbb_daily_agent` (skips other days) | Friday to Sunday ahead |
| `digest` | every day, after the 4 AM load | asset `cbb_daily_loaded` | `cbb_daily_agent` | yesterday (Pacific) |
| `movers` | Monday afternoon, after the new poll is loaded | asset `cbb_rankings_loaded` | `cbb_movers_agent` | the new AP and Coaches polls |
| `saturday_live` | hourly on Saturdays, 7 AM to 11 PM (`0 7-23 * * 6`, `America/Los_Angeles`) | its own schedule, never an asset | `cbb_saturday_live` | Saturday so far |

Supporting DAGs: `cbb_rankings_weekly` (Mondays `0 13 * * 1` Pacific: waits for the new poll, reloads only `rankings` through
write-audit-publish, rebuilds `stg_cbbd__rankings+`, updates `cbb_rankings_loaded` only if a new poll week arrived; no poll by
6 PM, a holiday week, ends quietly) and the new task `week_complete` in `cbb_daily`, which updates `cbb_week_loaded` only on the
Sunday run. That run holds every Saturday final: the latest Saturday tip-off this season is 21:00 Pacific (05:00 UTC Sunday).
A Clear of a weekday `cbb_daily` run skips `week_complete` and so starts nothing weekly. The hourly Saturday DAG takes one CBBD
`games` call per run into `ops.saturday_games` (no Iceberg, no dbt), gates on that snapshot's age, and never updates
`cbb_daily_loaded` or `cbb_week_loaded`.

One post per series, platform and **period covered** (`include/cbb/rules.py`): the weekly series by the Saturday the game week ends
with, `slate` by its Friday, `digest` by its date, `movers` by the poll week, `saturday_live` by date and hour. A rejected post frees
its slot (AG-05). For a post made by hand for an earlier period: `python -m cbb.agent.run --series upcoming --period 2026-12-19`.

Run from the repo root, with `.venv-dev`:

```
PYTHONPATH=include .venv-dev/bin/python -m cbb.agent.run --series slate
PYTHONPATH=include .venv-dev/bin/python -m cbb.agent.run --series slate --fixtures agent/fixtures
PYTHONPATH=include .venv-dev/bin/python -m cbb.agent.run --series leaders --max-quarantine-pct 0
```

The first queues a real post, the second is a dry run on the frozen fixtures that writes nothing, and the third shows a
blocked gate (it tightens the quarantine limit below today's share, and logs `skipped_data_quality`).

### Publishing to X (R-057)

The capstone never holds an X token. `social_publisher` (soc, the sibling repo) posts to @marc4data and enforces the daily cap
(8 a day), the 30-minute gap, the hash check and its own off switch; this project decides **when** and hands it each approved post.

1. **Approve** a post in the reviewer app. Approval stores `approved_at_utc` and `approved_text_sha256` (SHA-256 of the exact
   text) on the `ops.post_queue` row. The text of an approved post cannot change: soc refuses any other text.
2. **Publish time** per series is `agent.series.<series>.publish` in `include/cbb/config.yaml`, Pacific: `digest` 8 AM the day after
   its date (so, today), `upcoming`, `standouts`, `leaders` Sunday 9 AM, `slate` Friday 9 AM, `movers` Monday 5 PM, `saturday_live`
   as soon as approved. It is stored as the post's `scheduled_for_utc` when the post is queued. **Due is the later of that time and
   the approval**, so a post goes out at its time, or within ten minutes of approval if that has passed.
3. **`cbb_publish`** runs every ten minutes (`publish.cron`). It sends each approved, due, unpublished post to
   `uv run --directory <publish.soc_repo> publish-external` (one manifest on stdin, one JSON line back), oldest first, and records
   `publish_status`, `platform_post_id`, `platform_url`, `published_at_utc`, `publish_error` and the manifest on the row, plus an
   `agent_action_log` row (`published_to_x`, or `published_to_sandbox` for a dry run). `waiting` (soc's switch is off, the daily
   cap, or the gap) is not an error: the post is tried again in ten minutes. `refused` for any other reason (a hash mismatch) waits
   for Marc. `failed` is retried. `outcome_unknown` is never sent again and posts an alert. The DAG updates no asset.
4. **The switch is `publish.live` in `include/cbb/config.yaml`.** It is `false`: every hand-over is a dry run and the row shows
   `dry_run`. To go live Marc reads a dry run (the row's `publish_manifest` and the calendar page), then, in this order:
   `uv run x-login` and `X_PUBLISH_ENABLED=1` in soc's `.env` (soc README, "Posts from other projects"), then sets
   `publish.live: true` here. Both switches must be on: either one off gives `dry_run` or `waiting`, never a post.

The reviewer app's Content calendar shows each post's publish status, its due time in Pacific and, once published, a link to it on X.
`scripts/r057_migrate.py` added the columns to the live table once and pinned the posts approved before this round.

### What a post looks like (R-044)

A post is a short text plus one graphic. The MCP server draws the graphic inside `queue_post` from mart rows
(`include/cbb/render/`, matplotlib); no model draws or edits it.

| Series | Graphic |
|---|---|
| slate | one chart per game day: tip-off time across, where to watch down, up to 20 games |
| upcoming | table of the 10 best games coming up: net ratings, line and total, TV |
| leaders | a table per category the post cites, with each player's other numbers |
| standouts | each cited player's points by game, with the earlier games' average and ±1 and ±2 standard deviations |
| movers | the biggest moves in the poll, with each team's results since the previous poll |

A queued post's images are in `data/posts/<post_id>.png` (a slate has one per day, `-2`, `-3`); their paths and hashes are
in `ops.post_queue.images`. To preview a format from today's data without drafting or queueing anything:

```
PYTHONPATH=include .venv-dev/bin/python -m cbb.agent.run --series movers --render-only
```

The preview is written to `data/previews/`. Sample posts with their graphics are in `agent/fixtures/samples/`.

To reject a queued post, which also frees that series' slot for the week:

```
PYTHONPATH=include .venv-dev/bin/python scripts/review_post.py --series slate --reason "why"
```

### Design decisions

- **The validator checks numbers against the data, not who each number belongs to** (R-046). A right number attached to the
  wrong team, or a claim with no number in it, would pass. Human review of the queue (`ready_for_review`) is the control.
- **Graphics come from rows, text comes from the model.** Every number in an image is read straight from a mart.

### Ask it from Claude Desktop

In Claude Desktop open Settings, Developer, Edit Config, add this to `claude_desktop_config.json` (use your own absolute
paths), then quit and reopen Claude Desktop. The server reads `.env` itself, so no secret goes in that file.

```json
{
  "mcpServers": {
    "cbb": {
      "command": "/Users/marcalexander/automagical/bootcamp_ai_engr/capstone_cbb/.venv-dev/bin/python",
      "args": ["-m", "cbb.mcp.server"],
      "env": {"PYTHONPATH": "/Users/marcalexander/automagical/bootcamp_ai_engr/capstone_cbb/include"}
    }
  }
}
```

Then ask, for example, "what are this weekend's best games?" (series `slate`) or "who is leading the country in assists?"
(series `leaders`). Desktop has all four tools, so it can also queue a post for review: `queue_post` still checks every
number and still refuses a second post for the same series and week,
unless the earlier one was rejected.
