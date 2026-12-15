from datetime import date, timedelta

import streamlit as st

from lib import names, query, start, today_utc

start("Agent history", "agent_history", "Every agent run and human review, newest first. A skipped run says which rule blocked it.")
n = names()
st.sidebar.header("Filters")
series = st.sidebar.multiselect("Series", ["upcoming", "slate", "leaders", "standouts", "movers"])
outcomes = query("agent_history", f"select distinct outcome from {n['ops']}.agent_action_log order by 1").outcome.tolist()
outcome = st.sidebar.multiselect("Outcome", outcomes)
span = st.sidebar.date_input("Run date range", (today_utc() - timedelta(days=60), today_utc()))
st.sidebar.caption("Season, conference and team do not apply: a run is about a series, not a team.")
size = st.sidebar.selectbox("Rows per page", [25, 50, 100], index=0)

where, params = ["run_time_utc >= %s", "run_time_utc < dateadd(day, 1, %s::date)"], [str(span[0]), str(span[-1])]
if series:
    where.append("series in (" + ", ".join(["%s"] * len(series)) + ")"); params += series
if outcome:
    where.append("outcome in (" + ", ".join(["%s"] * len(outcome)) + ")"); params += outcome
w = " and ".join(where)
total = int(query("agent_history", f"select count(*) c from {n['ops']}.agent_action_log where {w}", tuple(params)).c[0])
if total == 0:
    st.info("No agent run matches these filters. The agent runs only when its DAG is unpaused, or by hand.")
    st.stop()
pages = max(1, -(-total // size))
page = st.number_input(f"Page (of {pages})", min_value=1, max_value=pages, value=1, step=1)
rows = query("agent_history", f"""select run_time_utc, series, outcome, action, decision:rule::string as blocking_rule,
        coalesce(decision:reason::string, decision:why::string) as reason, to_json(decision) as decision, model, prompt_version,
        tokens_in, tokens_out, run_id from {n['ops']}.agent_action_log where {w}
    order by run_time_utc desc limit %s offset %s""", tuple(params) + (size, (page - 1) * size))
st.caption(f"{total} rows, {size} per page. Skips show their rule in blocking_rule; reviews show a reason.")
st.dataframe(rows, hide_index=True, use_container_width=True)
