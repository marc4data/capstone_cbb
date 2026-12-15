import streamlit as st

from lib import start

start("Live", "live")
st.info("The live game poller is request R-008 and is not built yet, so there is no live game state, poll tier or last-poll time "
        "to show. This page stays empty on purpose: nothing here is made up (NFR-03).")
st.write("When R-008 lands, this page will show the games in progress, the polling tier (2 or 10 minutes) and when it last polled.")
