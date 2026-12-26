"""Shared UI layer: session state, the "archive" design system, motion, theme switch.

Design: black-and-white paper and photography, lowercase grotesk headlines, mono file
labels, and one highlighter-yellow accent (the same colour that marks evidence).
Both Streamlit themes (light/dark) are defined in .streamlit/config.toml; the CSS
below follows whichever is active through the data-dm-theme attribute set by THEME_JS.
"""
from __future__ import annotations

import json
import uuid
from html import escape

import streamlit as st

from core.models import CATEGORIES, PENDING
from core.run_logger import RunLogger

AI_LABEL = ("AI-assisted results: a person must review them. "
            "DocuMind supports policy review and is not legal advice.")
SEV_COLOR = {"High": "red", "Medium": "orange", "Low": "gray"}
ORDER = ["contradiction", "labour", "needs_review", "missing", "change", "ambiguous"]
CAT_ICON = {
    "contradiction": ":material/sync_problem:", "labour": ":material/gavel:",
    "needs_review": ":material/rule:", "missing": ":material/help_center:",
    "change": ":material/difference:", "ambiguous": ":material/blur_on:",
}
PAGE_PATHS = ["", "documents", "findings", "evidence", "ask", "reports"]
PHOTO = "app/static/"  # relative, so it also works when hosted under a sub-path
_KEEP = ("analysis", "staged", "chat", "reviewer", "selected_finding", "upload_dir")


# ------------------------------------------------------------------ state ----
@st.cache_resource
def _sessions() -> dict:
    """In-memory store so a page reload (e.g. after a theme switch) keeps the work."""
    return {}


def init_state():
    if "sid" not in st.session_state:
        store = _sessions()
        sid = st.query_params.get("s")
        if sid and sid in store:
            for k, v in store[sid].items():
                st.session_state.setdefault(k, v)
        else:
            sid = uuid.uuid4().hex[:12]
        st.session_state.sid = sid
    st.session_state.setdefault("analysis", None)
    st.session_state.setdefault("selected_finding", None)
    st.session_state.setdefault("chat", [])
    st.session_state.setdefault("reviewer", "")
    st.session_state.setdefault("staged", [])
    if "logger" not in st.session_state:
        st.session_state.logger = RunLogger()
    if st.query_params.get("s") != st.session_state.sid:
        st.query_params["s"] = st.session_state.sid


def remember():
    store = _sessions()
    store[st.session_state.sid] = {k: st.session_state.get(k) for k in _KEEP if k in st.session_state}
    while len(store) > 100:  # keep memory bounded
        store.pop(next(iter(store)))


def theme_type() -> str:
    try:
        return st.context.theme.type or "light"
    except Exception:
        return "light"


# ------------------------------------------------------------------ style ----
CSS = r"""
<style>
:root, html[data-dm-theme="light"] {
  --paper:#F3F2EE; --surface:#FFFFFF; --ink:#121212; --muted:#6F6D66; --line:#DCD9D1;
  --hl:#E8FF47; --hl-soft:rgba(232,255,71,.55); --sheet:#FFFFFF; --photo-blend:multiply;
  --shadow:0 1px 0 rgba(18,18,18,.04), 0 18px 40px -24px rgba(18,18,18,.35);
  --shadow-lift:0 2px 0 rgba(18,18,18,.05), 0 30px 60px -28px rgba(18,18,18,.45);
  --grain-opacity:.05; --hi:#D92D20; --med:#DC6803; --low:#8E8C85;
}
html[data-dm-theme="dark"] {
  --paper:#0E0E0E; --surface:#161616; --ink:#ECEAE4; --muted:#9B998F; --line:#2B2B2B;
  --hl:#E8FF47; --hl-soft:rgba(232,255,71,.28); --sheet:#ECEAE4; --photo-blend:multiply;
  --shadow:0 1px 0 rgba(255,255,255,.03), 0 18px 40px -24px rgba(0,0,0,.9);
  --shadow-lift:0 2px 0 rgba(255,255,255,.04), 0 30px 60px -24px rgba(0,0,0,1);
  --grain-opacity:.07; --hi:#F97066; --med:#FDB022; --low:#A3A19A;
}
.block-container {padding-top: 3.6rem; padding-bottom: 5rem; max-width: 1280px;}
h1, h2, h3, h4 {letter-spacing: -0.025em;}
::selection {background: var(--hl); color: #121212;}

/* film grain over the whole app, like printed paper */
[data-testid="stApp"]::after {content:""; position:fixed; inset:0; pointer-events:none; z-index:999990;
  opacity:var(--grain-opacity); mix-blend-mode:multiply;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");}
html[data-dm-theme="dark"] [data-testid="stApp"]::after {mix-blend-mode:screen;}

/* logo swap in dark mode */
html[data-dm-theme="dark"] [data-testid="stSidebarHeader"] img,
html[data-dm-theme="dark"] [data-testid="stHeaderLogo"] img {content:url("app/static/logo_dark.svg");}
html[data-dm-theme="dark"] [data-testid="stSidebarCollapsedControl"] img {content:url("app/static/logo_icon_dark.svg");}

/* ---------- labels & type ---------- */
.dm-label {font-family:'JetBrains Mono', Menlo, monospace; font-size:.72rem; font-weight:600;
  letter-spacing:.14em; text-transform:uppercase; color:var(--muted);}
.dm-label b {color:var(--ink); font-weight:600;}
.dm-display {font-family:'Inter Tight','Helvetica Neue',Arial,sans-serif; font-weight:800;
  letter-spacing:-.045em; line-height:.92; color:var(--ink); text-transform:lowercase; margin:0;}
.dm-mark {background:linear-gradient(var(--hl),var(--hl)) no-repeat 0 88% / 0% 42%;
  animation:dm-sweep .9s cubic-bezier(.7,0,.2,1) .55s forwards; padding:0 .06em; color:inherit;}
html[data-dm-theme="dark"] .dm-mark {background-position:0 100%; background-size:0% 80%; border-radius:6px;
  animation:dm-sweep-dark .9s cubic-bezier(.7,0,.2,1) .55s forwards;}
@keyframes dm-sweep-dark {to {background-size:100% 80%; color:#121212;}}
@keyframes dm-sweep {to {background-size:100% 42%;}}
.dm-sub {color:var(--muted); font-size:1.04rem; line-height:1.55; max-width:560px;}

/* ---------- hero ---------- */
.dm-hero {position:relative; display:grid; grid-template-columns:1.15fr .85fr; gap:28px; align-items:center;
  padding:8px 0 10px;}
.dm-hero.compact {grid-template-columns:1fr 260px; padding-bottom:2px;}
.dm-hero h1.dm-display {font-size:clamp(3rem,7.2vw,6.4rem); margin:14px 0 18px;}
.dm-hero.compact h1.dm-display {font-size:clamp(2.4rem,4.6vw,4rem); margin:10px 0 10px;}
.dm-hero > div > * {animation:dm-up .8s cubic-bezier(.2,.7,.2,1) both;}
.dm-hero > div > *:nth-child(2) {animation-delay:.08s;} .dm-hero > div > *:nth-child(3) {animation-delay:.16s;}
.dm-hero > div > *:nth-child(4) {animation-delay:.24s;}
@keyframes dm-up {from {opacity:0; transform:translateY(22px);} to {opacity:1; transform:none;}}
.dm-art {position:relative; height:100%; min-height:300px; display:flex; align-items:center; justify-content:center;}
.dm-hero.compact .dm-art {min-height:170px;}
.dm-sheetbox {position:relative; background:var(--sheet); border-radius:18px; padding:14px; box-shadow:var(--shadow);
  transform:rotate(2.2deg); animation:dm-in 1s cubic-bezier(.2,.7,.2,1) .15s both, dm-float 8s ease-in-out 1.2s infinite;
  transition:transform .5s cubic-bezier(.2,.7,.2,1);}
.dm-sheetbox:hover {transform:rotate(0deg) scale(1.03);}
.dm-sheetbox img {display:block; width:100%; max-height:420px; object-fit:contain; mix-blend-mode:var(--photo-blend);
  border-radius:10px;}
.dm-hero.compact .dm-sheetbox img {max-height:170px;}
@keyframes dm-in {from {opacity:0; transform:translateY(40px) rotate(8deg);} to {opacity:1;}}
@keyframes dm-float {0%,100% {translate:0 0; rotate:0deg;} 50% {translate:0 -12px; rotate:-1.2deg;}}
.dm-sheetbox::before {content:""; position:absolute; top:-16px; left:34px; width:26px; height:58px; z-index:3;
  background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 26 58'%3E%3Cpath d='M8 46V10a5 5 0 0 1 10 0v38a8 8 0 0 1-16 0V14' fill='none' stroke='%238a8a8a' stroke-width='2.4' stroke-linecap='round'/%3E%3C/svg%3E") no-repeat center/contain; opacity:.9;}
.dm-tag {position:absolute; bottom:-14px; right:18px; background:var(--ink); color:var(--paper);
  font-family:'JetBrains Mono',monospace; font-size:.68rem; letter-spacing:.12em; text-transform:uppercase;
  padding:6px 12px; border-radius:999px; box-shadow:var(--shadow); animation:dm-up .8s .7s both;}
.dm-flyer {position:absolute; width:54px; height:68px; background:var(--sheet); border:1px solid var(--line);
  border-radius:4px; box-shadow:var(--shadow); opacity:.0; animation:dm-fly 9s linear infinite;}
.dm-flyer::before {content:""; position:absolute; inset:12px 9px auto; height:30px;
  background:repeating-linear-gradient(var(--muted) 0 1.5px, transparent 1.5px 7px); opacity:.35;}
@keyframes dm-fly {0% {opacity:0; transform:translate(0,40px) rotate(-12deg);} 12% {opacity:.9;}
  80% {opacity:.7;} 100% {opacity:0; transform:translate(-140px,-300px) rotate(28deg);}}

/* ---------- stats & counters ---------- */
.dm-stats {display:flex; gap:34px; flex-wrap:wrap; margin-top:22px;}
.dm-stat .n {font-family:'Inter Tight',sans-serif; font-weight:800; font-size:2.2rem; letter-spacing:-.04em;
  color:var(--ink); line-height:1;}
.dm-stat .l {font-family:'JetBrains Mono',monospace; font-size:.68rem; letter-spacing:.12em; text-transform:uppercase;
  color:var(--muted); margin-top:6px;}

/* ---------- marquee ---------- */
.dm-marquee {overflow:hidden; border-block:1px solid var(--line); padding:12px 0; margin:26px 0 30px;
  mask-image:linear-gradient(90deg,transparent,#000 8%,#000 92%,transparent);}
.dm-marquee .track {display:flex; gap:42px; width:max-content; animation:dm-scroll 38s linear infinite;}
.dm-marquee:hover .track {animation-play-state:paused;}
.dm-marquee span {font-family:'JetBrains Mono',monospace; font-size:.78rem; letter-spacing:.1em;
  text-transform:uppercase; color:var(--muted); white-space:nowrap;}
.dm-marquee span i {font-style:normal; color:var(--ink); background:var(--hl-soft); padding:1px 6px; border-radius:4px;}
@keyframes dm-scroll {to {transform:translateX(-50%);}}

/* ---------- cards ---------- */
.dm-grid {display:grid; gap:16px;}
.dm-grid.g2 {grid-template-columns:1.2fr 1fr;} .dm-grid.g3 {grid-template-columns:repeat(3,1fr);} .dm-grid.g4 {grid-template-columns:repeat(4,1fr);}
.dm-card {position:relative; background:var(--surface); border:1px solid var(--line); border-radius:18px;
  padding:18px; box-shadow:var(--shadow); overflow:hidden; height:100%;
  transition:transform .45s cubic-bezier(.2,.7,.2,1), box-shadow .45s, border-color .3s;
  animation:dm-up .8s cubic-bezier(.2,.7,.2,1) both; animation-delay:calc(var(--i,0) * 90ms + .2s);}
.dm-card:hover {transform:translateY(-6px) rotate(-.4deg); box-shadow:var(--shadow-lift); border-color:var(--ink);}
.dm-card .ph {background:var(--sheet); border-radius:12px; height:170px; display:flex; align-items:center;
  justify-content:center; overflow:hidden; margin-bottom:16px;}
.dm-card .ph img {height:100%; width:100%; object-fit:cover; mix-blend-mode:var(--photo-blend);
  filter:grayscale(1) contrast(1.05); transition:transform .8s cubic-bezier(.2,.7,.2,1);}
.dm-card:hover .ph img {transform:scale(1.07) rotate(-1deg);}
.dm-card h4 {font-family:'Inter Tight',sans-serif; font-weight:700; font-size:1.18rem; margin:6px 0 6px;
  letter-spacing:-.02em; color:var(--ink); padding:0;}
.dm-card p {color:var(--muted); font-size:.92rem; line-height:1.5; margin:0;}
.dm-card .num {font-family:'Inter Tight',sans-serif; font-weight:800; font-size:3.2rem; letter-spacing:-.05em;
  line-height:1; color:transparent; -webkit-text-stroke:1.4px var(--ink); transition:color .4s;}
.dm-card:hover .num {color:var(--hl); -webkit-text-stroke-color:var(--ink);}
.dm-card .arrow {position:absolute; top:16px; right:16px; width:30px; height:30px; border-radius:999px;
  border:1px solid var(--line); display:flex; align-items:center; justify-content:center; font-size:14px;
  color:var(--ink); transition:all .35s;}
.dm-card:hover .arrow {background:var(--ink); color:var(--paper); transform:rotate(-45deg);}

/* spotlight that follows the pointer */
.dm-spot::before {content:""; position:absolute; inset:0; pointer-events:none; opacity:0; transition:opacity .3s;
  background:radial-gradient(260px circle at var(--mx,50%) var(--my,50%), var(--hl-soft), transparent 70%);}
.dm-spot:hover::before {opacity:.55;}

/* KPI tiles */
.dm-kpi {background:var(--surface); border:1px solid var(--line); border-radius:18px; padding:16px 18px;
  box-shadow:var(--shadow); position:relative; overflow:hidden; animation:dm-up .7s both;
  animation-delay:calc(var(--i,0) * 80ms); transition:transform .4s cubic-bezier(.2,.7,.2,1);}
.dm-kpi:hover {transform:translateY(-4px);}
.dm-kpi .n {font-family:'Inter Tight',sans-serif; font-weight:800; font-size:2.6rem; letter-spacing:-.05em;
  line-height:1; margin-top:10px; color:var(--ink);}
.dm-kpi.accent {background:var(--ink);} .dm-kpi.accent .n {color:var(--hl);} .dm-kpi.accent .dm-label {color:var(--paper); opacity:.7;}
html[data-dm-theme="dark"] .dm-kpi.accent {background:var(--hl); border-color:var(--hl);}
html[data-dm-theme="dark"] .dm-kpi.accent .n, html[data-dm-theme="dark"] .dm-kpi.accent .dm-label {color:#121212;}

/* AI notice */
.dm-notice {display:flex; gap:10px; align-items:center; border:1px dashed var(--line); color:var(--muted);
  border-radius:999px; padding:7px 14px; font-size:.82rem; margin:4px 0 18px; width:fit-content; max-width:100%;}
.dm-notice .dot {width:8px; height:8px; border-radius:99px; background:var(--hl); box-shadow:0 0 0 0 var(--hl);
  animation:dm-ping 2.4s infinite; flex:none;}
@keyframes dm-ping {0% {box-shadow:0 0 0 0 rgba(232,255,71,.8);} 80%,100% {box-shadow:0 0 0 10px rgba(232,255,71,0);}}

/* review progress ring (conic gradient; animates through the registered --p) */
@property --p {syntax:'\3c number\3e '; inherits:false; initial-value:0;}
.dm-ring {display:flex; align-items:center; gap:14px;}
.dm-ring .dial {width:84px; height:84px; border-radius:50%; flex:none;
  background:conic-gradient(var(--ink) calc(var(--p) * 1%), var(--line) 0);
  -webkit-mask:radial-gradient(farthest-side, transparent calc(100% - 9px), #000 calc(100% - 8px));
  mask:radial-gradient(farthest-side, transparent calc(100% - 9px), #000 calc(100% - 8px));
  animation:dm-dial 1.3s cubic-bezier(.2,.7,.2,1) both; transition:--p 1s cubic-bezier(.2,.7,.2,1);}
@keyframes dm-dial {from {--p:0;}}
.dm-ring .pct {font-family:'Inter Tight',sans-serif; font-weight:800; font-size:1.6rem; letter-spacing:-.04em; color:var(--ink);}

/* attention list rows */
.dm-row {display:flex; gap:12px; align-items:baseline; padding:11px 2px; border-bottom:1px solid var(--line);
  animation:dm-up .6s both; animation-delay:calc(var(--i,0) * 70ms + .1s); transition:padding .3s, background .3s;}
.dm-row:hover {padding-left:10px; background:linear-gradient(90deg,var(--hl-soft),transparent 60%);}
.dm-row .id {font-family:'JetBrains Mono',monospace; font-size:.75rem; color:var(--muted); flex:none;}
.dm-row .t {color:var(--ink); font-size:.93rem;}
.dm-pill {font-family:'JetBrains Mono',monospace; font-size:.66rem; letter-spacing:.08em; text-transform:uppercase;
  padding:2px 8px; border-radius:999px; border:1px solid currentColor; flex:none;}
.dm-pill.High {color:var(--hi);} .dm-pill.Medium {color:var(--med);} .dm-pill.Low {color:var(--low);}

/* document folders */
.dm-files {display:flex; gap:10px; flex-wrap:wrap;}
.dm-file {position:relative; background:var(--surface); border:1px solid var(--line); border-radius:4px 12px 12px 12px;
  padding:12px 14px 10px; min-width:200px; flex:1 1 200px; box-shadow:var(--shadow); animation:dm-up .6s both;
  animation-delay:calc(var(--i,0) * 60ms); transition:transform .35s cubic-bezier(.2,.7,.2,1);}
.dm-file::before {content:""; position:absolute; top:-9px; left:-1px; width:72px; height:10px; background:var(--surface);
  border:1px solid var(--line); border-bottom:none; border-radius:6px 10px 0 0;}
.dm-file:hover {transform:translateY(-5px) rotate(-.6deg);}
.dm-file .nm {font-weight:600; font-size:.88rem; color:var(--ink); word-break:break-all;}
.dm-file .rl {margin-top:6px;}
.dm-file.previous {opacity:.62;}

/* receipt after an analysis run */
.dm-receipt {background:var(--surface); border:1px solid var(--line); border-radius:18px; padding:18px 20px;
  box-shadow:var(--shadow); animation:dm-up .6s both;}
.dm-receipt .ln {display:flex; justify-content:space-between; align-items:center; padding:7px 0;
  border-bottom:1px dashed var(--line); animation:dm-up .5s both; animation-delay:calc(var(--i,0) * 160ms + .1s);}
.dm-receipt .ln:last-child {border-bottom:none;}
.dm-tick {display:inline-block; width:7px; height:13px; border-right:2.4px solid var(--ink);
  border-bottom:2.4px solid var(--ink); transform:rotate(45deg) scale(0); margin:0 12px -1px 4px;
  animation:dm-tick .45s cubic-bezier(.3,1.6,.5,1) forwards; animation-delay:calc(var(--i,0) * 160ms + .35s);}
@keyframes dm-tick {to {transform:rotate(45deg) scale(1);}}

/* scanning loader */
.dm-scan {display:flex; gap:16px; align-items:center; padding:12px 0;}
.dm-scan .pg {position:relative; width:46px; height:58px; background:var(--sheet); border:1px solid var(--line);
  border-radius:4px; overflow:hidden;}
.dm-scan .pg::before {content:""; position:absolute; inset:10px 8px auto; height:34px;
  background:repeating-linear-gradient(#9b998f 0 1.5px, transparent 1.5px 6px); opacity:.6;}
.dm-scan .pg::after {content:""; position:absolute; left:0; right:0; height:10px; background:var(--hl);
  box-shadow:0 0 18px 6px var(--hl-soft); animation:dm-scanline 1.1s ease-in-out infinite alternate;}
@keyframes dm-scanline {from {top:-6px;} to {top:52px;}}

/* ---------- native widgets ---------- */
button[data-testid^="stBaseButton"] {transition:transform .25s cubic-bezier(.2,.7,.2,1), box-shadow .25s !important;}
button[data-testid^="stBaseButton"]:hover {transform:translateY(-2px);}
button[data-testid^="stBaseButton"]:active {transform:translateY(0) scale(.97);}
button[data-testid="stBaseButton-primary"] {box-shadow:0 10px 24px -12px rgba(0,0,0,.6);
  font-weight:600; padding-left:1.3rem; padding-right:1.3rem;}
html[data-dm-theme="dark"] button[data-testid="stBaseButton-primary"] {color:#121212 !important;}
html[data-dm-theme="dark"] button[data-testid="stBaseButton-primary"] p {color:#121212 !important;}
[data-testid="stFileUploaderDropzone"] {border:1.5px dashed var(--line) !important; border-radius:16px !important;
  background:var(--surface) !important; transition:border-color .3s, background .3s;}
[data-testid="stFileUploaderDropzone"]:hover {border-color:var(--ink) !important;}

.stTabs [data-baseweb="tab-list"] {gap:6px; flex-wrap:wrap;}
.stTabs [data-baseweb="tab"] {border:1px solid var(--line); border-radius:999px; padding:6px 14px; height:auto;
  transition:all .25s;}
.stTabs [data-baseweb="tab"]:hover {border-color:var(--ink);}
.stTabs [aria-selected="true"] {background:var(--ink); border-color:var(--ink);}
.stTabs [aria-selected="true"] p, .stTabs [aria-selected="true"] span {color:var(--paper) !important;}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {display:none;}

/* finding cards: the container key carries the severity */
[class*="st-key-card-"] {background:var(--surface); border-radius:18px !important; box-shadow:var(--shadow);
  position:relative; transition:transform .4s cubic-bezier(.2,.7,.2,1), box-shadow .4s;
  animation:dm-up .55s cubic-bezier(.2,.7,.2,1) both;}
[class*="st-key-card-"]:hover {transform:translateY(-3px); box-shadow:var(--shadow-lift);}
[class*="st-key-card-High"] {border-left:6px solid var(--hi) !important;}
[class*="st-key-card-Medium"] {border-left:6px solid var(--med) !important;}
[class*="st-key-card-Low"] {border-left:6px solid var(--low) !important;}
[class*="st-key-card-High"]::after {content:""; position:absolute; top:-9px; right:56px; width:78px; height:20px;
  background:rgba(232,255,71,.8); transform:rotate(-4deg); border-radius:2px; box-shadow:0 2px 6px rgba(0,0,0,.12);
  animation:dm-clipin .6s cubic-bezier(.2,.7,.2,1) .2s both;}
@keyframes dm-clipin {from {transform:translateY(-14px); opacity:0;}}
[class*="st-key-card-"] blockquote {border-left:2px solid var(--ink); margin:6px 0 2px; padding:8px 14px;
  border-radius:0 10px 10px 0; background:linear-gradient(var(--hl-soft),var(--hl-soft)) no-repeat 0 0 / 0% 100%;
  transition:background-size .6s cubic-bezier(.7,0,.2,1);}
[class*="st-key-card-"]:hover blockquote {background-size:100% 100%;}
.dm-quote-meta {font-family:'JetBrains Mono',monospace; font-size:.72rem; color:var(--muted); margin:0 0 8px 2px;}
.dm-quote-meta b {color:var(--ink); font-weight:600;}
.dm-kv {font-size:.92rem; margin:4px 0; color:var(--ink);}
.dm-kv b {font-family:'JetBrains Mono',monospace; font-size:.7rem; letter-spacing:.1em; text-transform:uppercase;
  color:var(--muted); margin-right:6px;}

/* evidence */
.dm-docsheet {background:var(--sheet); color:#121212; border-radius:14px; padding:22px 24px; line-height:1.7;
  box-shadow:var(--shadow); font-size:.98rem; animation:dm-up .6s both;}
.dm-docsheet h5 {font-family:'Inter Tight',sans-serif; color:#121212; margin:0 0 10px; font-size:1.05rem;}
.dm-docsheet mark {color:#121212; background:linear-gradient(#E8FF47,#E8FF47) no-repeat 0 0 / 0% 100%;
  animation:dm-sweep2 1s cubic-bezier(.7,0,.2,1) .4s forwards; padding:1px 2px; border-radius:3px; font-weight:600;}
@keyframes dm-sweep2 {to {background-size:100% 100%;}}
[data-testid="stImage"] img {border-radius:12px;}

/* chat */
[data-testid="stChatMessage"] {background:var(--surface); border:1px solid var(--line); border-radius:18px;
  box-shadow:var(--shadow); animation:dm-up .45s both;}
[data-testid="stChatInput"] {border-radius:999px !important;}

/* sidebar */
[data-testid="stSidebar"] .dm-side {font-size:.8rem; color:var(--muted); line-height:1.65;}
[data-testid="stSidebar"] .dm-side b {color:var(--ink);}
[data-testid="stSidebarNavLink"] {transition:padding .25s, background .25s; border-radius:999px;}
[data-testid="stSidebarNavLink"]:hover {padding-left:1.1rem;}

/* page-turn overlay used by the theme switch */
.dm-turn {position:fixed; inset:0; z-index:999999; pointer-events:none; animation:dm-turn .45s ease forwards;}
@keyframes dm-turn {from {clip-path:circle(0% at 96% 4%);} to {clip-path:circle(150% at 96% 4%);}}

@media (max-width: 900px) {
  .dm-hero, .dm-hero.compact {grid-template-columns:1fr;} .dm-grid.g2, .dm-grid.g3, .dm-grid.g4 {grid-template-columns:1fr 1fr;}
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {animation-duration:.001s !important; animation-iteration-count:1 !important;
    transition-duration:.001s !important;}
  .dm-mark {background-size:100% 42%;}
}
</style>
"""

THEME_JS = r"""
<script>
(function () {
  const root = document.documentElement;
  function lum(c) { const m = (c || "").match(/[\d.]+/g); if (!m) return 1;
    return (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]) / 255; }
  function sync() {
    const app = document.querySelector('[data-testid="stApp"]'); if (!app) return;
    const t = lum(getComputedStyle(app).backgroundColor) < 0.5 ? "dark" : "light";
    if (root.dataset.dmTheme !== t) root.dataset.dmTheme = t;
    // count-up numbers that have not run yet
    document.querySelectorAll(".dm-count:not([data-done])").forEach(function (el) {
      el.dataset.done = "1"; const to = parseFloat(el.dataset.to || el.textContent) || 0;
      const dec = (el.dataset.dec | 0); const t0 = performance.now(); const dur = 1100;
      (function step(now) { const p = Math.min(1, (now - t0) / dur); const e = 1 - Math.pow(1 - p, 3);
        el.textContent = (to * e).toFixed(dec); if (p < 1) requestAnimationFrame(step); })(t0);
    });
  }
  if (!window.__dmSync) {
    window.__dmSync = setInterval(sync, 250);
    document.addEventListener("pointermove", function (e) {
      document.querySelectorAll(".dm-spot").forEach(function (el) {
        const r = el.getBoundingClientRect();
        el.style.setProperty("--mx", (e.clientX - r.left) + "px");
        el.style.setProperty("--my", (e.clientY - r.top) + "px");
      });
    }, {passive: true});
  }
  sync();
})();
</script>
"""


def inject_css():
    st.html(CSS)
    st.html(THEME_JS, unsafe_allow_javascript=True)


def switch_theme(mode: str):
    """Save the choice the way Streamlit's own Settings menu does, then reload with a page-turn."""
    js = """
<script>
(function () {
  const mode = %s, pages = %s;
  let base = location.pathname;
  for (const p of pages) { if (p && base.endsWith("/" + p)) { base = base.slice(0, -p.length); break; } }
  if (!base.endsWith("/")) base += "/";
  const paths = new Set([base, base.replace(/\\/$/, "") || "/"]);
  pages.forEach(function (p) { if (p) paths.add(base + p); });
  paths.forEach(function (p) { localStorage.setItem("stActiveTheme-" + p + "-v2", JSON.stringify(mode)); });
  const o = document.createElement("div"); o.className = "dm-turn";
  o.style.background = mode === "Dark" ? "#0E0E0E" : "#F3F2EE"; document.body.appendChild(o);
  setTimeout(function () { location.reload(); }, 420);
})();
</script>""" % (json.dumps(mode), json.dumps(PAGE_PATHS))
    st.html(js, unsafe_allow_javascript=True)


# ------------------------------------------------------------- components ----
CLIP_SVG = ""  # the clip is drawn by CSS (.dm-sheetbox::before); inline SVG is stripped by st.html


def hero(label: str, title_html: str, sub_html: str = "", photo: str | None = None, tag: str = "",
         stats: list[tuple] | None = None, compact: bool = False, flyers: bool = False):
    stats_html = ""
    if stats:
        stats_html = "<div class='dm-stats'>" + "".join(
            f"<div class='dm-stat'><div class='n'><span class='dm-count' data-to='{v}'>{v}</span>{escape(suf)}</div>"
            f"<div class='l'>{escape(lbl)}</div></div>" for v, suf, lbl in stats) + "</div>"
    art = ""
    if photo:
        fly = "".join(f"<div class='dm-flyer' style='left:{x}%;top:{y}%;animation-delay:{d}s'></div>"
                      for x, y, d in ((70, 70, 0), (82, 62, 3), (60, 80, 6))) if flyers else ""
        tag_html = f"<div class='dm-tag'>{escape(tag)}</div>" if tag else ""
        art = (f"<div class='dm-art'>{fly}<div class='dm-sheetbox'>{CLIP_SVG}"
               f"<img src='{PHOTO}{photo}' alt=''>{tag_html}</div></div>")
    st.html(f"<div class='dm-hero{' compact' if compact else ''}'><div>"
            f"<div class='dm-label'>{label}</div><h1 class='dm-display'>{title_html}</h1>"
            f"<div class='dm-sub'>{sub_html}</div>{stats_html}</div>{art}</div>")


def page_header(label: str, title_html: str, sub_html: str, photo: str | None = None, tag: str = ""):
    hero(label, title_html, sub_html, photo=photo, tag=tag, compact=True)


def ai_banner():
    """NFR3 / L2: visible on every screen that shows AI output."""
    st.html(f"<div class='dm-notice'><span class='dot'></span>{escape(AI_LABEL)}</div>")


def marquee(items: list[str]):
    row = "".join(f"<span>{it}</span>" for it in items)
    st.html(f"<div class='dm-marquee'><div class='track'>{row}{row}</div></div>")


def photo_cards(cards: list[dict], cols: int = 3):
    html = "".join(
        f"<div class='dm-card dm-spot' style='--i:{i}'><div class='arrow'>&#8599;</div>"
        + (f"<div class='ph'><img src='{PHOTO}{c['photo']}' alt=''></div>" if c.get("photo") else "")
        + (f"<div class='num'>{c['num']}</div>" if c.get("num") else "")
        + f"<div class='dm-label'>{c.get('label', '')}</div><h4>{escape(c['title'])}</h4><p>{c['text']}</p></div>"
        for i, c in enumerate(cards))
    st.html(f"<div class='dm-grid g{cols}'>{html}</div>")


def kpis(items: list[tuple]):
    """items: (label, value, accent?)"""
    html = "".join(f"<div class='dm-kpi{' accent' if acc else ''}' style='--i:{i}'><div class='dm-label'>"
                   f"{escape(lbl)}</div><div class='n'><span class='dm-count' data-to='{v}'>{v}</span></div></div>"
                   for i, (lbl, v, acc) in enumerate(items))
    st.html(f"<div class='dm-grid g{len(items)}'>{html}</div>")


def review_ring(done: int, total: int, caption: str = "reviewed"):
    pct = 0 if not total else done / total
    st.html(f"<div class='dm-ring'><div class='dial' style='--p:{pct * 100:.1f}'></div><div>"
            f"<div class='pct'>{pct:.0%}</div><div class='dm-label'>{done}/{total} {escape(caption)}</div></div></div>")


def scanning(text: str):
    return (f"<div class='dm-scan'><div class='pg'></div><div class='pg' style='animation-delay:.2s'></div>"
            f"<div><div class='dm-label'>working</div><div style='font-weight:600'>{escape(text)}</div></div></div>")


def severity_badge(sev: str) -> str:
    return f":{SEV_COLOR.get(sev, 'gray')}-badge[{sev}]"


def category_label(cat: str) -> str:
    return CATEGORIES.get(cat, cat)


def pending_count(findings) -> int:
    return sum(f.status == PENDING for f in findings)


def require_analysis():
    a = st.session_state.get("analysis")
    if a is None:
        hero("FILE — EMPTY", "nothing <span class='dm-mark'>here</span> yet.",
             "Upload documents and run the analysis first.", photo="archive_box.jpg", tag="archive", compact=True)
        st.page_link("views/2_Documents.py", label="Go to Documents", icon=":material/arrow_forward:")
        st.stop()
    return a


def stage_sample():
    """Put the 8 synthetic NovaTech documents on the Documents page."""
    from pathlib import Path

    from core.text_utils import family_key

    sample = Path(__file__).resolve().parent / "sample_data"
    roles = json.load(open(sample / "roles.json", encoding="utf-8"))
    st.session_state.staged = [{"name": n, "path": str(sample / n), "role": r, "family": family_key(n),
                                "role_set": True} for n, r in roles.items()]
