import streamlit as st

from core.evidence_view import docx_section_html, render_pdf_evidence
from ui_common import ai_banner, init_state, page_header, require_analysis, severity_badge

init_state()
a = require_analysis()
page_header("FILE 04 &nbsp;/&nbsp; <b>evidence</b>", "read the <span class='dm-mark'>source.</span>",
            "Each quote in its original document: highlighted on the PDF page, or inside its DOCX section.",
            photo="paper_stack.jpg", tag="side by side")
ai_banner()

with_ev = [f for f in a.findings if f.evidence]
if not with_ev:
    st.info("No findings with quotes.")
    st.stop()
ids = [f.finding_id for f in with_ev]
sel = st.session_state.selected_finding if st.session_state.selected_finding in ids else ids[0]
fid = st.selectbox("Finding", ids, index=ids.index(sel),
                   format_func=lambda i: f"{i} · {next(f.title for f in with_ev if f.finding_id == i)}")
st.session_state.selected_finding = fid
f = next(x for x in with_ev if x.finding_id == fid)

with st.container(border=True, key=f"card-{f.severity}-ev"):
    st.markdown(f"### {f.title}\n{severity_badge(f.severity)}  {f.explanation}")

cols = st.columns(len(f.evidence), gap="medium")
for col, e in zip(cols, f.evidence):
    doc = a.docs[e.doc_id]
    with col, st.container(border=True):
        st.markdown(f":material/description: **{e.doc_name}**  \n{e.location()}")
        st.caption(("Verified: " if e.verified else "Not verified: ") + e.verify_note)
        if doc.kind == "pdf":
            img, found, full = render_pdf_evidence(doc, e, resolution=180, context_pt=110)
            st.image(img, width="stretch")
            if not found:
                st.caption("Could not locate the sentence on the page image; the quote is still in the text.")
            with st.expander("Show full page"):
                st.image(full, width="stretch")
        else:
            st.html(docx_section_html(a.chunks, e))
st.caption("Read the original sentences above before marking the finding Confirmed or False positive.")
st.page_link("views/3_Analysis.py", label="Back to findings", icon=":material/arrow_back:")
