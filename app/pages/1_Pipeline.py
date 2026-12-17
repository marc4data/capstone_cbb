from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import altair as alt
import streamlit as st

from cbb.schedule import next_daily_run
from lib import CFG, names, query, start, today_utc

start("Pipeline", "pipeline", "What has run, when the next run is due, how big the data is, and how much of the API budget is spent.")
n = names()
st.sidebar.header("Filters")
span = st.sidebar.date_input("Run date range", (today_utc() - timedelta(days=30), today_utc()))
lo, hi = (span if isinstance(span, tuple) and len(span) == 2 else (span[0], span[0]) if isinstance(span, tuple) else (span, span))
st.sidebar.caption("Season, conference and team do not apply here: a run loads every team.")

now = datetime.now(timezone.utc)
due = next_daily_run(CFG["daily"]["schedule_cron"], now)
pac = ZoneInfo("America/Los_Angeles")
a, b = st.columns(2)
a.metric("Next cbb_daily run", f"{due:%a %b %d, %H:%M} UTC", f"{due.astimezone(pac):%a %I:%M %p} Pacific")
b.metric("Schedule", CFG["daily"]["schedule_cron"], "UTC, from config.yaml (daily.schedule_cron)")

st.subheader("Load history")
runs = query("pipeline", f"""select ds, airflow_run_id, recorded_at_utc, status, failed_task, error,
        summary:plan:dates::string as dates_loaded,
        summary:plan:pool:remaining::int as api_pool_left, summary:verification:failed::int as verify_failed,
        summary:dbt:build:counts::string as dbt_build, summary:dbt:test:counts::string as dbt_test,
        summary:dbt:test:quarantine:quarantined_games::int as quarantined, summary:dbt:test:quarantine:share_pct::float as quarantined_pct
    from {n['ops']}.pipeline_run_log where dag_id = 'cbb_daily' and ds between %s and %s order by recorded_at_utc desc""", (str(lo), str(hi)))
if runs.empty:
    st.info(f"No cbb_daily run is recorded between {lo} and {hi}. The run log holds a row only when a run succeeded.")
else:
    st.dataframe(runs, hide_index=True, use_container_width=True)
    st.caption("A row is written only after dbt succeeds (record_run), so this lists successful runs; a failed run is in Airflow.")

st.subheader("fct_plays row count (FR-40: more than 1,000,000, one row per play)")
fr40 = f"select count(*) as plays, count(distinct play_id) as distinct_plays, min(game_date) as first_day, max(game_date) as last_day from {n['marts']}.fct_plays"
st.code(fr40, language="sql")
plays = query("pipeline", fr40, slow=True)
st.dataframe(plays, hide_index=True)
ok = int(plays.plays[0]) > 1_000_000 and plays.plays[0] == plays.distinct_plays[0]
(st.success if ok else st.error)("Both counts are above 1,000,000 and equal." if ok else "FR-40 is not met: check the counts above.")

st.subheader("CBBD API calls this month against the pool")
limit = CFG["budget"]["monthly_limit"]
calls = query("pipeline", f"""select to_date(called_at_utc) as day, caller, count(*) as calls, count_if(status <> 200) as non_200
    from {n['ops']}.api_call_log where called_at_utc >= date_trunc('month', current_date()) and to_date(called_at_utc) between %s and %s
    group by 1, 2 order by 1 desc, 2""", (str(lo), str(hi)))
if calls.empty:
    st.info("No CBBD call is logged in this range.")
else:
    st.metric(f"Calls in range (pool {limit:,} a month, shared with the football project)", f"{int(calls.calls.sum()):,}")
    st.altair_chart(alt.Chart(calls).mark_bar().encode(x="day:T", y="calls:Q", color="caller:N", tooltip=["day", "caller", "calls", "non_200"]),
                    use_container_width=True)
    st.dataframe(calls, hide_index=True, use_container_width=True)
st.caption("The call log starts with the first pipeline run; the 5,054 calls of the 2026-12-12 raw pull are only in logs/api_calls.jsonl. "
           "GET /info is the authority on what is left.")

st.subheader("How fresh each raw table is")
daily = {i["dataset"] for k in ("windowed", "per_date", "season_wide") for i in CFG["daily"][k]}
tables = ["games", "games_media", "games_teams", "games_players", "plays_date", "rankings", "teams", "stats_player_season",
          "ratings_adjusted", "conferences", "conferences_history", "plays_types", "lines"]
fresh = query("pipeline", " union all ".join(
    f"select '{t}' as dataset, max(\"_loaded_at_utc\") as last_loaded_utc, datediff('hour', max(\"_loaded_at_utc\"), sysdate()) as hours_ago, "
    f"count(*) as row_count from {n['raw']}.\"{n['prefix']}{t}\"" for t in tables) + " order by hours_ago desc", slow=True)
fresh["daily_table"] = fresh.dataset.isin(daily)
fresh["state"] = fresh.apply(lambda r: "not refreshed daily" if not r.daily_table else "error (54 h+)" if r.hours_ago >= 54
                             else "warn (30 h+)" if r.hours_ago >= 30 else "fresh", axis=1)
st.dataframe(fresh.drop(columns="daily_table"), hide_index=True, use_container_width=True)
st.caption("dbt warns at 30 hours and errors at 54 hours on the tables the daily run refreshes (DQ-07).")
