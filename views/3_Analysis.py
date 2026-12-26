from html import escape

import pandas as pd
import streamlit as st

from core.models import PENDING, REVIEW_STATES, ROLES
from core.rule_checks import extract_facts
from ui_common import CAT_ICON, ai_banner, category_label, init_state, page_header, require_analysis, review_ring, severity_badge

init_state()
a = require_analysis()
pending = sum(f.status == PENDING for f in a.findings)
head, ring = st.columns([4, 1.1], vertical_alignment="center")
with head:
    page_header("FILE 03 &nbsp;/&nbsp; <b>findings</b>", "review the <span class='dm-mark'>pile.</span>",
                f"{len(a.findings)} findings · {pending} pending. Open the evidence, then mark each one "
                "<b>Confirmed</b> or <b>False positive</b>.")
with ring:
    review_ring(len(a.findings) - pending, len(a.findings))
ai_banner()

counts = a.counts()
f1, f2 = st.columns([2, 1])
with f1:
    sev_filter = st.segmented_control("Severity", ["High", "Medium", "Low"], selection_mode="multi",
                                      default=["High", "Medium", "Low"])
with f2:
    st.write("")
    only_pending = st.toggle("Pending only", value=False)

order = ["contradiction", "labour", "needs_review", "missing", "change", "ambiguous"]
tabs = st.tabs([f"{CAT_ICON[c]} {category_label(c)} ({counts.get(c, 0)})" for c in order]
               + [":material/donut_large: Coverage"])
HELP = {
    "contradiction": "Two documents in force give different rules for the same group of employees.",
    "labour": "Compared with the minimums of the Vietnam Labour Code 2019. This is a flag for HR, "
              "not a legal conclusion.",
    "needs_review": "Different rules for different groups (e.g. all staff vs managers). Often an intended "
                    "exception, so not counted as a contradiction.",
    "missing": "Items a policy of this type usually contains but this document does not.",
    "change": "Differences between a previous and a current version. Intended changes, not conflicts.",
    "ambiguous": "Phrases that different readers may apply differently.",
}


def render_finding(f):
    with st.container(border=True, key=f"card-{f.severity}-{f.finding_id}"):
        top = st.columns([5, 1.6])
        source = "AI" if f.source == "llm" else "Rule"
        top[0].markdown(f"**{f.finding_id} · {f.title}**  \n{severity_badge(f.severity)} "
                        f":gray-badge[{source}] :gray-badge[Confidence {f.confidence:.0%}]")
        new_status = top[1].selectbox("Review", REVIEW_STATES, index=REVIEW_STATES.index(f.status),
                                      key=f"rev-{a.run_id}-{f.finding_id}", label_visibility="collapsed")
        if new_status != f.status:
            f.status = new_status
            st.session_state.logger.log_review(a.run_id, f.finding_id, new_status,
                                               st.session_state.reviewer or "(no name)")
            st.toast(f"{f.finding_id}: {new_status}", icon=":material/check:")
        if f.category == "change":
            st.caption(f"{f.extra.get('change', '')} · {f.extra.get('old_doc', '')} → {f.extra.get('new_doc', '')}")
        for e in f.evidence:
            mark = ("<span style='color:var(--ink)'>&#10003; verified</span>" if e.verified
                    else f"<span style='color:var(--hi)'>&#10007; not verified – {escape(e.verify_note)}</span>")
            st.markdown(f"> {e.quote}")
            st.html(f"<div class='dm-quote-meta'><b>{escape(e.doc_name)}</b> · {escape(e.location())} · {mark}</div>")
        if f.category == "missing":
            st.caption(f"Document: {f.extra.get('doc_name')}")
        st.html(f"<div class='dm-kv'><b>Why:</b> {escape(f.explanation)}</div>"
                f"<div class='dm-kv'><b>Suggested action:</b> {escape(f.action)}</div>")
        if f.evidence and st.button("Open evidence", key=f"ev-{f.finding_id}", icon=":material/find_in_page:",
                                    type="tertiary"):
            st.session_state.selected_finding = f.finding_id
            st.switch_page("views/4_Evidence.py")


for tab, cat in zip(tabs, order):
    with tab:
        st.caption(HELP[cat])
        items = [f for f in a.findings if f.category == cat and f.severity in (sev_filter or [])
                 and (not only_pending or f.status == PENDING)]
        if not items:
            st.info("Nothing here with the current filters.", icon=":material/check_circle:")
        for f in items:
            render_finding(f)

with tabs[-1]:
    st.caption("\"0 findings\" only means nothing was found in what DocuMind checked. "
               "This table shows how far each document was checked.")
    facts = extract_facts(a.chunks)
    rows = []
    for d in a.docs.values():
        cs = [c for c in a.chunks if c.doc_id == d.doc_id]
        with_fact = {f.chunk.chunk_id for f in facts if f.chunk.doc_id == d.doc_id}
        in_findings = {e.chunk_id for f in a.findings for e in f.evidence if e.doc_id == d.doc_id}
        rows.append({"Document": d.name, "Role": ROLES.get(d.role, d.role), "Chunks": len(cs),
                     "Chunks with comparable numbers": len(with_fact), "Chunks cited in findings": len(in_findings),
                     "Parsing warnings": "; ".join(d.warnings) or "—"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if a.settings.llm_provider == "none":
        st.info("Rules-only mode: conflicts without numbers (e.g. \"personal devices allowed\" vs \"personal "
                "devices forbidden\") are not detected. Turn on an LLM on the Documents page to check them.",
                icon=":material/lightbulb:")
