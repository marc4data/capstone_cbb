from datetime import date, timedelta

import pandas as pd
import streamlit as st

from cbb.review import NotReviewable, review_post
from lib import ROOT, connection, jsonish, names, query, season_of, start, today_utc

start("Content calendar", "content_calendar", "Queued posts, newest first, with their graphics, footnotes and the evidence the agent logged. "
      "Approving pins the exact text; `cbb_publish` then hands an approved post to social_publisher at its time (or within 10 minutes "
      "if that has passed). While `publish.live` is false in the config, that is a dry run and nothing reaches X.")
n = names()
posts = query("content_calendar", f"""select p.post_id, p.series, p.platform, p.post_text, p.post_len, p.scheduled_for_utc, p.review_status,
        p.approved_at_utc, p.publish_status, p.platform_url, p.published_at_utc, p.publish_error,
        p.source_rows, p.images, a.run_time_utc as queued_at_utc, a.evidence, a.model, a.prompt_version, a.tokens_in, a.tokens_out
    from {n['ops']}.post_queue p
    left join {n['ops']}.agent_action_log a on a.outcome = 'queued' and a.decision:post_id::string = p.post_id
    order by coalesce(a.run_time_utc, p.scheduled_for_utc) desc""")
if posts.empty:
    st.info("No post has been queued yet. The weekly agent queues posts when its DAG runs, or by hand (see the README).")
    st.stop()
posts["week"] = pd.to_datetime(posts.scheduled_for_utc).dt.strftime("%G-W%V")
posts["season"] = posts.scheduled_for_utc.map(season_of)

st.sidebar.header("Filters")
series = st.sidebar.multiselect("Series", sorted(posts.series.unique()))
statuses = sorted(posts.review_status.unique())
status = st.sidebar.multiselect("Status", statuses, default=[s for s in ["ready_for_review"] if s in statuses])
week = st.sidebar.multiselect("ISO week", sorted(posts.week.unique(), reverse=True))
season = st.sidebar.multiselect("Season", sorted(posts.season.unique()))
team = st.sidebar.text_input("Post mentions team or player")
span = st.sidebar.date_input("Scheduled date range", (today_utc() - timedelta(days=60), today_utc() + timedelta(days=14)))
st.sidebar.caption("Conference does not apply: a post names teams and players, not conferences.")
v = posts
for col, picked in (("series", series), ("review_status", status), ("week", week), ("season", season)):
    if picked:
        v = v[v[col].isin(picked)]
if team:
    v = v[v.post_text.str.contains(team, case=False, regex=False)]
if isinstance(span, tuple) and len(span) == 2:
    day = pd.to_datetime(v.scheduled_for_utc).dt.date
    v = v[(day >= span[0]) & (day <= span[1])]
if v.empty:
    this = pd.Timestamp.utcnow().strftime("%G-W%V")
    st.info(f"No post matches these filters ({len(posts)} posts exist in all)." + (" There are no posts this week." if this not in posts.week.values else ""))
    st.stop()

counts = v.review_status.value_counts().to_dict()
st.write(" · ".join(f"**{k}**: {c}" for k, c in counts.items()))
size = 5
pages = max(1, -(-len(v) // size))
page = st.number_input(f"Page (of {pages})", min_value=1, max_value=pages, value=1, step=1)

def pacific(ts) -> str:
    return pd.Timestamp(ts).tz_localize("UTC").tz_convert("America/Los_Angeles").strftime("%a %Y-%m-%d %-I:%M %p PT")


def publish_line(p) -> str:
    """R-057: where the post is on its way to X. Due is the later of the series' time and the approval."""
    if p.review_status != "approved":
        return f"Publishes at {pacific(p.scheduled_for_utc)} once approved (or within 10 minutes of approval if that has passed)."
    due = pacific(max(p.scheduled_for_utc, p.approved_at_utc)) if pd.notna(p.approved_at_utc) else "?"
    status = p.publish_status if isinstance(p.publish_status, str) else "not yet handed over"
    return f"Publish: **{status}** · due {due}"


for _, p in v.iloc[(page - 1) * size: page * size].iterrows():
    badge = {"ready_for_review": ":orange", "approved": ":green", "rejected": ":red"}.get(p.review_status, ":gray")
    with st.container(border=True):
        st.markdown(f"### {p.series} · {p.platform} · {badge}[{p.review_status}]  \n"
                    f"week {p.week} · scheduled {p.scheduled_for_utc:%Y-%m-%d %H:%M} UTC · queued {p.queued_at_utc} · post `{p.post_id}`")
        text_col, image_col = st.columns([2, 3])
        with text_col:
            st.write(p.post_text)
            st.markdown(publish_line(p))
            if isinstance(p.platform_url, str) and p.platform_url:
                st.markdown(f"[On X]({p.platform_url}) · published {pacific(p.published_at_utc)}")
            if isinstance(p.publish_error, str) and p.publish_error:
                st.caption(f"Last answer from social_publisher: {p.publish_error}")
            if p.review_status == "approved":
                st.caption("The approved text is fixed: social_publisher refuses any other text, so there is no edit.")
            st.caption(f"{p.post_len} characters · {p.model or '—'} {p.prompt_version or ''} · tokens {p.tokens_in or 0} in, {p.tokens_out or 0} out")
        with image_col:
            images = jsonish(p.images) or []
            if not images:
                st.caption("No graphic: this post was queued in the text-only v1 format.")
            for img in images:
                path = ROOT / img["path"]
                if path.exists():
                    st.image(str(path), caption=f"{img['path']} · sha256 {img['sha256'][:12]}")
                else:
                    st.warning(f"Graphic not found on this machine: {img['path']} (graphics are stored under data/, outside git)")
        notes = jsonish(p.source_rows) or []
        with st.expander(f"Footnotes ({len(notes)})"):
            st.dataframe(pd.DataFrame(notes), hide_index=True, use_container_width=True) if notes else st.caption("none")
        ev = jsonish(p.evidence)
        with st.expander("Evidence from the action log"):
            if not ev:
                st.caption("No queued action row is linked to this post.")
            else:
                gate = ev.get("gate", {})
                st.write(f"Gate: **{gate.get('status', '?')}**, daily run {gate.get('daily_run_ds')}, quarantine {gate.get('quarantine_share_pct')}%, "
                         f"mart age {gate.get('mart_age_h')} h. Candidates offered: {len(ev.get('candidate_ids', []))}. "
                         f"Rejected drafts before this one: {len(ev.get('rejections', []))}.")
                for r in ev.get("rejections", []):
                    st.caption("Rejected draft: " + r["post_text"][:200] + " — " + "; ".join(r["reasons"]))
                st.json(ev, expanded=False)
        if p.review_status == "ready_for_review":
            with st.form(f"review-{p.post_id}"):
                reason = st.text_input("Reason (required to reject)", key=f"reason-{p.post_id}")
                ok, no, _ = st.columns([1, 1, 6])
                approve, reject = ok.form_submit_button("Approve", type="primary"), no.form_submit_button("Reject")
                if approve or reject:
                    try:
                        cur = connection("content_calendar").cursor()
                        done = review_post(cur, n["db"], n["ops_schema"], p.post_id, "approve" if approve else "reject", reason, source="app")
                        st.cache_data.clear()
                        st.success(f"{done['review_status']}: logged as {done['run_id']}")
                        st.rerun()
                    except (ValueError, NotReviewable) as err:
                        st.error(str(err))
        else:
            st.caption(f"Reviewed: {p.review_status}. Only a ready_for_review post can be approved or rejected.")
