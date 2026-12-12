# NCAA men's basketball content pipeline

DataExpert.io boot camp capstone. Real NCAA men's basketball data (CollegeBasketballData.com plus
NCAA.com news) lands in Iceberg on AWS Glue, flows through Snowflake and dbt, passes a quality gate and
feeds an agent that queues a weekly series of social posts. A Streamlit app shows the pipeline.

The spec is [REQUIREMENTS.md](REQUIREMENTS.md); the rules for AI assistants are in [CLAUDE.md](CLAUDE.md).

## Setup

```
python3.12 -m venv .venv-dev && . .venv-dev/bin/activate && pip install -r requirements-dev.txt
cp .env.example .env
pre-commit install
pytest -q
```

Fill `.env` (git-ignored). Every variable is listed, with a comment, in [.env.example](.env.example).
Thresholds, intervals and budgets are in [include/cbb/config.yaml](include/cbb/config.yaml), never in code.

| Variable group | Purpose |
|---|---|
| `CBBD_*` | CollegeBasketballData.com key and base URL |
| `ANTHROPIC_*` | Claude API (news extraction, agent) |
| `SNOWFLAKE_*` | Snowflake account, role, warehouses, key-pair auth |
| `AWS_*`, `GLUE_*`, `PYICEBERG_*`, `ICEBERG_CATALOG` | Glue catalog and S3 warehouse for Iceberg |
| `ALERT_WEBHOOK_URL` | Slack-compatible alert webhook |

## Layout

See the tree in [CLAUDE.md](CLAUDE.md). Airflow runs under the Astro CLI in standalone mode, not Docker, on its own port beside other projects:
`astro dev start --standalone --port 8081 --no-proxy --no-browser` (needs `uv` on PATH). UI: http://localhost:8081.

## API budget

All CBBD calls go through `include/cbb/api` (logged, budget-guarded, retried). Limits are in `config.yaml`.

## Measured numbers (to be filled with real measurements)

- FR-07 call cost of one season: _not measured yet_
- FR-40 `fct_plays` count: _not measured yet_
- OP-14 runtime and credits: _not measured yet_

## Design decisions

_To be written as each decision is made (Iceberg + WAP, live data in native tables FR-14, keys FR-31,
time zones FR-32, the deferred MCP decision D5)._
