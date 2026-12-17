"""Home: where the pipeline stands, at a glance. The pages are in the sidebar."""
import streamlit as st

from lib import CFG, names, query, start

start("NCAA men's basketball content pipeline", "home", "Real data from CollegeBasketballData.com, through Iceberg, Snowflake and dbt, to a queue of posts a person reviews.")
n = names()
run = query("home", f"select ds, recorded_at_utc from {n['ops']}.pipeline_run_log where dag_id = 'cbb_daily' and status = 'success' order by recorded_at_utc desc limit 1")
queue = query("home", f"select review_status, count(*) n from {n['ops']}.post_queue group by 1")
games = query("home", f"select (select count(*) from {n['marts']}.mart_validated_games) validated, (select count(distinct game_id) from {n['quar']}.quarantine_games) quarantined")
ready = int(queue.loc[queue.review_status == "ready_for_review", "n"].sum())
a, b, c, d = st.columns(4)
a.metric("Latest cbb_daily run (ds)", str(run.ds[0]) if len(run) else "none")
b.metric("Posts waiting for review", ready)
c.metric("Validated games", f"{int(games.validated[0]):,}")
d.metric("Quarantined games", int(games.quarantined[0]))
st.page_link("pages/1_Pipeline.py", label="Pipeline: runs, next run, row counts, API budget, freshness")
st.page_link("pages/2_Live.py", label="Live: current games (not built yet)")
st.page_link("pages/3_Data_quality.py", label="Data quality: test results and quarantined games")
st.page_link("pages/4_Content_calendar.py", label="Content calendar: review queued posts")
st.page_link("pages/5_Agent_history.py", label="Agent history: every run, skips included")
