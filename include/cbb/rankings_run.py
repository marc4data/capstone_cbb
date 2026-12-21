"""R-055 steps for cbb_rankings_weekly. Each returns a small JSON summary (OP-21); DAG files only wire them."""
from __future__ import annotations

import os
from datetime import date

from cbb import rankings, runtime
from cbb.airflow_common import run_tag, tagged_connection
from cbb.config import load_config
from cbb.daily.window import season_of

CFG = load_config()


def _item() -> dict:
    return next(i for i in CFG["daily"]["season_wide"] if i["dataset"] == "rankings")


def known(ds: str, dag: str, task: str, run: str) -> dict:
    """What dim_ranking_calendar already holds for this season."""
    from cbb.snowflake_conn import connect
    with tagged_connection(connect, dag=dag, task=task, ds=ds, run=run) as conn:
        def execute(sql):
            cur = conn.cursor()
            cur.execute(sql)
            return cur.fetchall()
        return rankings.known_polls(execute, os.environ["SNOWFLAKE_DATABASE"], os.environ["DBT_SCHEMA_MARTS"], season_of(date.fromisoformat(ds)))


def look(ds: str, dag: str, task: str, run: str) -> dict:
    """One CBBD call: does the API have a poll newer than the warehouse's?"""
    season = season_of(date.fromisoformat(ds))
    have = known(ds, dag, task, run)
    with runtime.services(dag=dag, task=task, ds=ds, run=run) as svc:
        rows = svc.client.get("rankings", {"season": season}, CFG["rankings"]["caller"], run, run_tag(dag, task, ds, run))
    api = rankings.latest_poll_dates(rows)
    return {"known": have, "api": api, "new": rankings.new_polls(api, have), "calls": 1}


def load(ds: str, dag: str, task: str, run: str) -> dict:
    """Land the season's rankings (one call), replacing today's landing file."""
    from cbb.daily import extract
    tag = run_tag(dag, task, ds, run)
    with runtime.services(dag=dag, task=task, ds=ds, run=run) as svc:
        out = extract.extract_season_wide(_item(), [date.fromisoformat(ds)], client=svc.client, landing=svc.landing, ds=ds, run_id=run, tag=tag)
    return out


def subset_config() -> dict:
    """The daily config reduced to rankings, so the write-audit-publish helpers touch that one table."""
    return {"windowed": [], "per_date": [], "season_wide": [_item()]}
