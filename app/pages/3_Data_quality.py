from datetime import date, timedelta

import pandas as pd
import streamlit as st

from lib import CFG, names, query, start, today_utc

start("Data quality", "data_quality", "The quality gate: which games were held back, by which rule, and what the latest dbt tests said.")
n = names()

st.subheader("Games")
c = query("data_quality", f"select (select count(*) from {n['marts']}.fct_game) as total, (select count(*) from {n['marts']}.mart_validated_games) as validated, "
          f"(select count(distinct game_id) from {n['quar']}.quarantine_games) as quarantined")
total, validated, quarantined = (int(c[k][0]) for k in ("total", "validated", "quarantined"))
a, b, d, e = st.columns(4)
a.metric("All games", f"{total:,}")
b.metric("Validated", f"{validated:,}")
d.metric("Quarantined", quarantined)
e.metric("Quarantined share", f"{100 * quarantined / total:.2f}%", f"limit {CFG['dq']['max_quarantined_share_pct']}%", delta_color="off")
st.caption("Exhibitions are filtered, not failed (DQ-04), so total minus validated is a little more than the quarantined count.")

st.subheader("Latest dbt test results")
run = query("data_quality", f"select ds, airflow_run_id, status, failed_task, summary:dbt:build:counts::string as build, summary:dbt:test:counts::string as tests "
            f"from {n['ops']}.pipeline_run_log where dag_id = 'cbb_daily' order by recorded_at_utc desc limit 1")
if run.empty:
    st.info("No cbb_daily run is recorded yet, so there are no test results.")
else:
    st.write(f"Run **{run.ds[0]}** (`{run.airflow_run_id[0]}`): **{run.status[0]}**" + (f" at `{run.failed_task[0]}`" if run.failed_task[0] else ""))
    a, b = st.columns(2)
    a.write("dbt build counts"); a.code(run.build[0] or "none")
    b.write("dbt test counts"); b.code(run.tests[0] or "none")
    rid = run.airflow_run_id[0]
    warned = query("data_quality", f"""select s.key as step, t.value:test::string as warned_test, t.value:rows::int as failing_rows
        from {n['ops']}.pipeline_run_log r, lateral flatten(input => r.summary:dbt) s, lateral flatten(input => s.value:warned) t
        where r.airflow_run_id = %s
        union all select s.key, 'FAILED: ' || coalesce(f.value:node::string, ''), f.value:rows::int
        from {n['ops']}.pipeline_run_log r, lateral flatten(input => r.summary:dbt) s, lateral flatten(input => s.value:failed) f
        where r.airflow_run_id = %s order by 1, 2""", (rid, rid))
    if warned.empty:
        st.success("No test warned or failed in that run.")
    else:
        st.dataframe(warned, hide_index=True, use_container_width=True)

st.subheader("Quarantined games")
q = query("data_quality", f"""select qg.rule_failed, qg.game_id, g.season, g.game_date_local, g.away_team, g.home_team,
        ac.conference as away_conference, hc.conference as home_conference, qg.detail
    from {n['quar']}.quarantine_games qg left join {n['marts']}.fct_game g using (game_id)
    left join {n['marts']}.dim_team_season hc on hc.team_id = g.home_team_id and hc.season = g.season
    left join {n['marts']}.dim_team_season ac on ac.team_id = g.away_team_id and ac.season = g.season
    order by qg.rule_failed, g.game_date_local desc""")
st.sidebar.header("Filters")
seasons = sorted(q.season.dropna().unique().tolist())
season = st.sidebar.multiselect("Season", seasons, default=seasons)
confs = sorted(set(q.away_conference.dropna()) | set(q.home_conference.dropna()))
conf = st.sidebar.multiselect("Conference (either team)", confs)
team = st.sidebar.text_input("Team contains")
days = pd.to_datetime(q.game_date_local.dropna())
span = st.sidebar.date_input("Game date range", (days.min().date(), max(days.max().date(), today_utc())) if len(days) else (today_utc(), today_utc()))
v = q[q.season.isin(season) | q.season.isna()] if season else q
if conf:
    v = v[v.away_conference.isin(conf) | v.home_conference.isin(conf)]
if team:
    v = v[v.away_team.fillna("").str.contains(team, case=False) | v.home_team.fillna("").str.contains(team, case=False)]
if isinstance(span, tuple) and len(span) == 2:
    day = v.game_date_local.astype(str)
    v = v[(day >= str(span[0])) & (day <= str(span[1]))]
if quarantined == 0:
    st.success("No game is quarantined: every game passed every rule.")
elif v.empty:
    st.info(f"None of the {len(q)} quarantined games matches these filters.")
else:
    st.caption(f"{len(v)} of {len(q)} quarantined rows (one game can fail more than one rule).")
    st.dataframe(v, hide_index=True, use_container_width=True)
