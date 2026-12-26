import json

import pandas as pd
import streamlit as st

from core.report_generator import export_blockers, findings_csv, findings_pdf
from ui_common import ai_banner, init_state, page_header, require_analysis

init_state()
a = require_analysis()
page_header("FILE 06 &nbsp;/&nbsp; <b>reports</b>", "sign it <span class='dm-mark'>off.</span>",
            "Export the reviewed findings and trace every run.", photo="paper_stack.jpg", tag="pdf · csv")
ai_banner()

st.session_state.reviewer = st.text_input("Reviewer name", value=st.session_state.reviewer,
                                          placeholder="Required before exporting the PDF")
blockers = export_blockers(a)
c1, c2 = st.columns(2, gap="medium")
with c1, st.container(border=True):
    st.markdown("##### :material/table: Findings list (CSV)")
    st.caption("A working copy you can export at any time. Includes the review status column.")
    st.download_button("Download CSV", findings_csv(a), file_name=f"DocuMind_{a.run_id}.csv",
                       mime="text/csv", icon=":material/download:")
with c2, st.container(border=True):
    st.markdown("##### :material/picture_as_pdf: Review report (PDF)")
    if blockers:
        st.warning(f"{len(blockers)} High-severity findings are still pending: {', '.join(blockers)}. "
                   "Mark them Confirmed or False positive on the Findings page first.")
    elif not st.session_state.reviewer.strip():
        st.info("Enter the reviewer name to export the report.")
    else:
        st.download_button("Download PDF report", findings_pdf(a, st.session_state.reviewer.strip()),
                           file_name=f"DocuMind_report_{a.run_id}.pdf", mime="application/pdf",
                           type="primary", icon=":material/download:")

st.html("<div class='dm-label' style='margin:26px 0 4px'>run log</div>")
st.caption("Each run stores document hashes, settings, number of findings and duration, so every result "
           "can be traced.")
runs = st.session_state.logger.recent_runs()
if runs:
    df = pd.DataFrame(runs, columns=["Run ID", "Time", "Findings", "Duration (s)", "Settings"])
    df["Settings"] = df["Settings"].map(lambda s: ", ".join(f"{k}={v}" for k, v in json.loads(s).items()
                                                            if k != "checks"))
    st.dataframe(df, hide_index=True, width="stretch")
