import streamlit as st

from clearlab import ui

st.set_page_config(page_title="ClearLab", page_icon=":material/monitor_heart:", layout="wide")

st.session_state.setdefault("screen", "home")
st.session_state.setdefault("report", None)

ui.inject_css()

report = st.session_state["report"]
if st.session_state["screen"] == "results" and report:
    ui.render_results(
        report["results"],
        profile=report.get("profile"),
        questions=report.get("questions"),
        is_sample=report.get("is_sample", False),
    )
else:
    ui.render_home()
