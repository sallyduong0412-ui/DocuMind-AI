import os
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

from core.analyzer import Settings, run_analysis
from core.models import ROLES
from core.text_utils import family_key, guess_version
from ui_common import init_state, page_header, scanning, stage_sample

ROOT = Path(__file__).resolve().parent.parent
UPLOADS = ROOT / "data" / "uploads"
MAX_FILES = 10
ROLE_BY_LABEL = {v: k for k, v in ROLES.items()}
CHECKS = {"change": "Version changes", "contradiction": "Contradictions", "missing": "Missing information",
          "labour": "Vietnam Labour Code checks", "ambiguous": "Vague wording"}

init_state()
st.session_state.setdefault("staged", [])
st.session_state.setdefault("upload_dir", str(UPLOADS / uuid.uuid4().hex[:8]))

page_header("FILE 02 &nbsp;/&nbsp; <b>documents</b>", "fill the <span class='dm-mark'>archive.</span>",
            "Add 2–10 text-based PDF or DOCX files, set their roles, then run the analysis. Scanned PDFs are "
            "not supported yet (no OCR in this MVP). On the public web version, files are uploaded to the hosting "
            "server: use sample or anonymised documents only.", photo="archive_box.jpg", tag="pdf · docx")


def guess_roles(items):
    """Older year in the same family -> previous version; everything else -> current."""
    newest = {}
    for it in items:
        y = guess_version(it["name"])
        newest[it["family"]] = max(newest.get(it["family"], ""), y)
    for it in items:
        if it.get("role_set"):
            continue
        y = guess_version(it["name"])
        it["role"] = "previous" if y and y < newest[it["family"]] else "current"


with st.container(border=True):
    col_up, col_sample = st.columns([3, 1.2], gap="large")
    with col_up:
        uploaded = st.file_uploader("Upload policy documents", type=["pdf", "docx"], accept_multiple_files=True)
    with col_sample:
        st.markdown("**No files at hand?**")
        st.caption("8 synthetic HR documents for the fictional company NovaTech, with seeded conflicts, "
                   "changes and fake personal data.")
        if st.button("Load NovaTech sample", icon=":material/folder_open:", width="stretch"):
            stage_sample()
            st.rerun()

if uploaded:
    up_dir = Path(st.session_state.upload_dir)
    up_dir.mkdir(parents=True, exist_ok=True)
    known = {s["name"] for s in st.session_state.staged}
    for uf in uploaded:
        if uf.name in known:
            continue
        dest = up_dir / Path(uf.name).name
        dest.write_bytes(uf.getbuffer())
        st.session_state.staged.append({"name": uf.name, "path": str(dest), "role": "current",
                                        "family": family_key(uf.name)})
    guess_roles(st.session_state.staged)

staged = st.session_state.staged
if not staged:
    st.stop()

st.html("<div class='dm-label' style='margin:18px 0 4px'>step 2 · roles</div>"
        "<h3 style='margin:0 0 4px'>Set the role of each document</h3>")
st.caption("Roles decide how documents are compared. **Previous → Current** differences are reported as "
           "*changes*. Only two documents that are both in force (*Current* or *Reference*) can *contradict* "
           "each other. Files in the same *version family* are treated as versions of one document.")
df = pd.DataFrame([{"Document": s["name"], "Role": ROLES[s["role"]], "Version family": s["family"]}
                   for s in staged])
edited = st.data_editor(
    df, hide_index=True, width="stretch", num_rows="fixed",
    column_config={
        "Document": st.column_config.TextColumn(disabled=True, width="large"),
        "Role": st.column_config.SelectboxColumn(options=list(ROLES.values()), required=True),
        "Version family": st.column_config.TextColumn(help="Two files in the same family are two versions "
                                                           "of one document"),
    },
    key="role_editor",
)
for s, (_, row) in zip(staged, edited.iterrows()):
    s["role"] = ROLE_BY_LABEL.get(row["Role"], s["role"])
    s["family"] = (row["Version family"] or s["family"]).strip().lower()
    s["role_set"] = True

if st.button("Clear list", icon=":material/delete:", type="tertiary"):
    st.session_state.staged = []
    st.rerun()

st.html("<div class='dm-label' style='margin:18px 0 4px'>step 3 · settings</div>")
with st.expander("Settings", expanded=False, icon=":material/tune:"):
    scope_aware = st.toggle("Scope-aware comparison (recommended)", value=True,
                            help="Turn off to see the baseline: every different number is reported as a "
                                 "contradiction.")
    providers = {"No LLM (rules only, nothing sent to an AI provider)": "none",
                 "Ollama – LLM on the machine running this app": "ollama",
                 "Anthropic API": "anthropic",
                 "OpenAI-compatible API": "openai"}
    default = next((k for k, v in providers.items() if v == os.getenv("DOCUMIND_LLM", "none")), list(providers)[0])
    llm_label = st.selectbox("Language model", list(providers), index=list(providers).index(default))
    provider = providers[llm_label]
    model = st.text_input("Model name (leave empty for the default)", value=os.getenv("DOCUMIND_MODEL", ""))
    if provider in ("anthropic", "openai"):
        st.warning("Text chunks (with names, phone numbers, emails and ID numbers masked) will be sent to an "
                   "API provider abroad. Use synthetic or anonymised data only. API keys are read from "
                   "environment variables.", icon=":material/public:")
    checks = st.multiselect("Checks", list(CHECKS), default=list(CHECKS), format_func=CHECKS.get)

n = len(staged)
ok = 2 <= n <= MAX_FILES
if not ok:
    st.warning(f"You need between 2 and {MAX_FILES} documents ({n} now).")
if st.button(f"Analyze {n} documents", type="primary", icon=":material/play_arrow:", disabled=not ok):
    loader = st.empty()
    loader.html(scanning(f"Reading {n} documents, comparing clauses, verifying every quote…"))
    with st.spinner("Analyzing…", show_time=True):
        try:
            analysis = run_analysis(
                [{"path": s["path"], "role": s["role"], "name": s["name"], "family": s["family"]} for s in staged],
                Settings(scope_aware=scope_aware, llm_provider=provider, llm_model=model, checks=tuple(checks)),
                logger=st.session_state.logger,
            )
        except Exception as exc:
            st.error(f"Analysis failed: {exc}")
            st.stop()
    loader.empty()
    st.session_state.analysis = analysis
    st.session_state.chat = []
    t = analysis.timings
    steps = [("parse & chunk", f"{len(analysis.docs)} docs → {len(analysis.chunks)} chunks", t.get("parse")),
             ("index", "TF-IDF retrieval index", t.get("index")),
             ("detect", f"{len(analysis.findings)} findings", t.get("detect")),
             ("verify", f"{sum(len(f.evidence) for f in analysis.findings)} quotes checked against source", None)]
    st.html("<div class='dm-receipt'><div class='dm-label'>run receipt · " + analysis.run_id + "</div>" + "".join(
        f"<div class='ln' style='--i:{i}'><span><span class='dm-tick' style='--i:{i}'></span>"
        f"<b>{name}</b> &nbsp;<span style='color:var(--muted)'>{what}</span></span>"
        f"<span class='dm-label'>{'' if sec is None else str(sec) + ' s'}</span></div>"
        for i, (name, what, sec) in enumerate(steps)) + "</div>")
    for d in analysis.docs.values():
        for w in d.warnings:
            st.warning(f"{d.name}: {w}")
    st.page_link("views/3_Analysis.py", label="Review the findings", icon=":material/arrow_forward:")
