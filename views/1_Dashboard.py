import altair as alt
import pandas as pd
import streamlit as st

from core.models import CATEGORIES, PENDING, ROLES
from ui_common import (ORDER, ai_banner, hero, init_state, kpis, marquee, photo_cards, review_ring, stage_sample,
                       theme_type)

init_state()
a = st.session_state.analysis

STEPS = [
    {"num": "01", "label": "safe data", "title": "Use safe documents",
     "text": "Upload policies with personal data removed, or use the synthetic NovaTech set."},
    {"num": "02", "label": "roles", "title": "Set each role",
     "text": "Current, previous, draft or reference, so version changes are not reported as conflicts."},
    {"num": "03", "label": "evidence", "title": "Open the evidence",
     "text": "Read the highlighted sentence on its original page before you trust a finding."},
    {"num": "04", "label": "decision", "title": "Confirm or reject",
     "text": "Mark every finding Confirmed or False positive. The PDF stays locked until you do."},
]

if a is None:
    hero("FILE 00 &nbsp;/&nbsp; <b>policy consistency checker</b>",
         "every policy,<br>checked <span class='dm-mark'>twice.</span>",
         "Drop in your HR policies. DocuMind finds what changed, what contradicts, what is missing and what "
         "to check against the Vietnam Labour Code, and every finding points to the exact sentence on the page.",
         photo="flying_pages.jpg", tag="8 docs · 0.3 s", flyers=True,
         stats=[(30, "/30", "sample quotes verified"), (6, "", "issue types"), (0, "", "bytes sent to ai providers")])
    c1, c2, _ = st.columns([1.5, 1.1, 2.6])
    if c1.button("Try the NovaTech sample", type="primary", icon=":material/arrow_outward:", width="stretch"):
        stage_sample()
        st.switch_page("views/2_Documents.py")
    if c2.button("Upload my files", icon=":material/upload:", width="stretch"):
        st.switch_page("views/2_Documents.py")
    marquee(["contradictions", "<i>version changes</i>", "missing information", "labour code · art. 113",
             "<i>verified quotes</i>", "vague wording", "pii masking", "<i>scope-aware</i>", "evidence viewer",
             "human review"])
    photo_cards([
        {"photo": "archive_box.jpg", "label": "compare", "title": "Changes vs contradictions",
         "text": "Old versions go to the archive: a 2025 → 2026 edit is a change, two rules in force that "
                 "disagree are a contradiction."},
        {"photo": "paper_stack.jpg", "label": "verify", "title": "Evidence you can check",
         "text": "Code checks every quote against the original text and page. AI output that cannot be "
                 "verified is dropped."},
        {"photo": "desk_laptop.jpg", "label": "private", "title": "No AI provider needed",
         "text": "Rules-only mode sends nothing to an AI provider. Names, phones and IDs are masked before any "
                 "LLM call."},
    ])
    st.write("")
    st.html("<div class='dm-label' style='margin:26px 0 12px'>how to use it safely</div>")
    photo_cards(STEPS, cols=4)
    st.write("")
    photo_cards([{"photo": "typing_hands.jpg", "label": "assistant", "title": "Ask in plain English",
                  "text": "“How many days in advance must leave requests be submitted?” DocuMind answers from "
                          "your documents with citations, or says it could not find the answer."},
                 {"num": "≠", "label": "boundaries", "title": "Never about people",
                  "text": "DocuMind does not judge, rank or recommend decisions about employees. “No issues "
                          "found” does not mean a document has no issues."}], cols=2)
    st.stop()

# ---------------------------------------------------------------- results ----
done = sum(f.status != PENDING for f in a.findings)
high = [f for f in a.findings if f.severity == "High" and f.status == PENDING]
hero(f"FILE 01 &nbsp;/&nbsp; <b>overview</b> &nbsp;·&nbsp; run {a.run_id}",
     f"{len(a.findings)} findings,<br><span class='dm-mark'>{len(high)} urgent.</span>",
     f"{len(a.docs)} documents analysed in {a.duration_s} s. Start with the High-severity items, open their "
     "evidence, then confirm or reject each one.", photo="paper_stack.jpg", tag=f"{done}/{len(a.findings)} reviewed",
     compact=True)
ai_banner()
kpis([("documents", len(a.docs), False), ("chunks analysed", len(a.chunks), False),
      ("findings", len(a.findings), False), ("high, pending", len(high), True)])
st.write("")

counts = a.counts()
dark = theme_type() == "dark"
ink, muted = ("#ECEAE4", "#6B6A64") if dark else ("#121212", "#B9B6AD")
df = pd.DataFrame({"key": ORDER, "Category": [CATEGORIES[k] for k in ORDER], "Count": [counts.get(k, 0) for k in ORDER]})
df["tone"] = ["hot" if k == "contradiction" else ("ink" if k in ("labour", "needs_review") else "soft") for k in ORDER]

left, right = st.columns([3, 2], gap="large")
with left, st.container(border=True):
    st.html("<div class='dm-label'>findings by category</div>")
    bars = (alt.Chart(df).mark_bar(cornerRadiusEnd=999, height=18)
            .encode(x=alt.X("Count:Q", title=None, axis=alt.Axis(tickMinStep=1, grid=False, labels=False, ticks=False,
                                                                 domain=False)),
                    y=alt.Y("Category:N", sort=list(df["Category"]), title=None,
                            axis=alt.Axis(labelLimit=220, labelFontSize=13, ticks=False, domain=False,
                                          labelColor=ink, labelPadding=10)),
                    color=alt.Color("tone:N", scale=alt.Scale(domain=["hot", "ink", "soft"],
                                                              range=["#E8FF47" if dark else "#121212", ink, muted]),
                                    legend=None),
                    tooltip=["Category", "Count"]))
    labels = bars.mark_text(align="left", dx=8, fontWeight=700, fontSize=13, color=ink).encode(text="Count:Q")
    st.altair_chart((bars + labels).properties(height=260).configure_view(strokeWidth=0), width="stretch")
with right, st.container(border=True):
    review_ring(done, len(a.findings))
    st.html("<div class='dm-label' style='margin-top:16px'>needs your attention</div>" + (
        "".join(f"<div class='dm-row' style='--i:{i}'><span class='dm-pill {f.severity}'>{f.severity}</span>"
                f"<span class='id'>{f.finding_id}</span><span class='t'>{f.title}</span></div>"
                for i, f in enumerate(high[:5]))
        or "<div class='dm-row'><span class='t'>No High-severity findings left. Nice work.</span></div>"))
    st.page_link("views/3_Analysis.py", label="Review all findings", icon=":material/arrow_forward:")

st.html("<div class='dm-label' style='margin:22px 0 14px'>the archive · documents in this run</div>" +
        "<div class='dm-files'>" + "".join(
            f"<div class='dm-file {d.role}' style='--i:{i}'><div class='nm'>{d.name}</div>"
            f"<div class='rl dm-label'>{ROLES.get(d.role, d.role)} · {d.n_pages or 'docx'}"
            f"{' p' if d.n_pages else ''}</div></div>" for i, d in enumerate(a.docs.values())) + "</div>")
