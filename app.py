"""DocuMind AI – entry point.  Run:  streamlit run app.py"""
from pathlib import Path

import streamlit as st

from core.models import PENDING
from ui_common import init_state, inject_css, remember, switch_theme, theme_type

ASSETS = Path(__file__).resolve().parent / "assets"

st.set_page_config(page_title="DocuMind AI", page_icon=str(ASSETS / "logo_icon.svg"), layout="wide")
init_state()
inject_css()
st.logo(str(ASSETS / "logo.svg"), icon_image=str(ASSETS / "logo_icon.svg"), size="large")

pages = st.navigation({
    "Workspace": [
        st.Page("views/1_Dashboard.py", title="Overview", icon=":material/space_dashboard:", default=True),
        st.Page("views/2_Documents.py", title="Documents", icon=":material/folder_open:", url_path="documents"),
    ],
    "Review": [
        st.Page("views/3_Analysis.py", title="Findings", icon=":material/fact_check:", url_path="findings"),
        st.Page("views/4_Evidence.py", title="Evidence", icon=":material/find_in_page:", url_path="evidence"),
        st.Page("views/5_AI_Assistant.py", title="Ask DocuMind", icon=":material/forum:", url_path="ask"),
        st.Page("views/6_Reports.py", title="Reports & log", icon=":material/summarize:", url_path="reports"),
    ],
})

with st.sidebar:
    a = st.session_state.get("analysis")
    if a is not None:
        done = sum(f.status != PENDING for f in a.findings)
        llm = a.settings.llm_provider
        mode = "rules only · no AI provider" if llm == "none" else f"rules + llm ({llm})"
        st.html(
            "<div class='dm-side'><div class='dm-label'>current run</div>"
            f"<b>{len(a.docs)}</b> documents · <b>{len(a.findings)}</b> findings<br>"
            f"<b>{done}</b>/{len(a.findings)} reviewed<br>{mode}<br>"
            f"<span style='font-family:JetBrains Mono,monospace;font-size:.72rem'>{a.run_id}</span></div>"
        )
    else:
        st.html("<div class='dm-side'><div class='dm-label'>documind</div>Every policy, checked twice. "
                "Contradictions, changes and gaps, with evidence down to the page.</div>")
    current = "Dark" if theme_type() == "dark" else "Light"
    want = st.session_state.pop("want_theme", None)
    if want is None:
        st.session_state.appearance = current  # keep the control in step with the real theme

    def _picked():
        st.session_state.want_theme = st.session_state.appearance or current

    st.segmented_control("Appearance", ["Light", "Dark"], key="appearance", on_change=_picked,
                         format_func=lambda m: (":material/light_mode: " if m == "Light"
                                                else ":material/dark_mode: ") + m)
    if want and want != current:
        switch_theme(want)  # only after a real click

try:
    pages.run()
finally:
    remember()
