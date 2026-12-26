# DocuMind AI – Prototype

A consistency checker for the HR policy documents of Vietnamese SMEs.
Upload 2–10 PDF/DOCX files. DocuMind reports **version changes**, **contradictions**, **scope differences**,
**missing information**, **Vietnam Labour Code checks** and **vague wording**. Every finding points to the exact
sentence and page, and code verifies that the quote really exists in the original document.

> AI-assisted results: a person must review them. DocuMind supports policy review and is not legal advice.

## Run it (about 5 minutes)

Requires Python 3.11 or 3.12 (3.13 should work but is less tested).

**Windows:** double-click `run_windows.bat`.
**macOS / Linux:** `./run_mac_linux.sh`

Or by hand:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The browser opens `http://localhost:8501`. Click **Try the NovaTech sample**, then **Analyze 8 documents**.
### Design, light and dark mode

- Look: black-and-white "archive" style. Paper colours, B&W photos in `static/`, lowercase grotesk headlines,
  mono file labels and one highlighter-yellow accent (the same colour that marks evidence).
- **Light / Dark:** use the *Appearance* switch in the sidebar (or ⋮ → Settings). The page reloads with a short
  page-turn animation; your analysis, reviews and chat are kept (they are tied to the `?s=` id in the URL and held
  in server memory until the app restarts).
- Motion: highlighter sweep on headlines, floating photo sheets, count-up numbers, scrolling ticker, card hover
  lift, review progress ring, a scanning loader and an animated run receipt, typed-out assistant answers. Everything
  is plain CSS plus a small script in `ui_common.py`; it switches off when the OS asks for reduced motion.
- Colours for both themes: `.streamlit/config.toml`. Styles and components: `ui_common.py`.
- The photos in `static/` came from the team's moodboard. Check that you may use them before printing the poster or
  putting the app online, or replace them with your own photos (same file names).

## 5-step demo script

1. **Overview** → *Try the NovaTech sample* → check the role table (Handbook 2025 is *Previous version*) → *Analyze*.
2. **Findings** → *Contradictions* tab: ISS-001 (15 vs 12 days of annual leave).
3. Click **Open evidence** → both documents side by side, the sentence highlighted on the PDF page.
4. Set **Confirmed** or **False positive** for the High-severity findings.
5. **Reports & log** → enter the reviewer name → download the **PDF**. (The PDF is locked while High findings are pending.)

To show the improvement: in *Settings*, turn off **Scope-aware comparison**, analyse again and compare the number of
contradictions (13 vs 3).

## Three model modes

| Mode | Does data leave the device? | How to enable |
|---|---|---|
| Rules only (default) | No | Nothing to do |
| Ollama (local LLM) | No | Install [Ollama](https://ollama.com), run `ollama pull qwen2.5:7b`, pick *Ollama* in Settings |
| Anthropic / OpenAI API | Yes (names, phones, emails, ID numbers masked) | Set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`, pick it in Settings |

Rules-only mode catches contradictions **with numbers** (days, hours, money). Text-only conflicts (e.g. "personal devices
allowed" vs "personal devices forbidden") need an LLM. The API calls were only tested with a mock during development,
so try them with your own key before the demo.

## Evaluation (report part 5)

```bash
python evaluation/run_eval.py     # test campaigns T1–T5 + FR3, FR5, NFR1
python -m pytest -q               # 9 unit tests
```

Results are appended to `evaluation/evaluation_results.csv`. Results on the NovaTech set (rules only, mock LLM):

| Campaign | Result |
|---|---|
| T1 Quotes verbatim, on the right page | 30/30 |
| T2 Contradictions, **baseline** | precision 0.23 · recall 1.0 · F1 0.38 · 6/6 traps falsely flagged |
| T2 Contradictions, **improved** (scope-aware) | precision 1.0 · recall 1.0 · F1 1.0 · 0/6 traps flagged |
| T2 + LLM layer (mock) | 4/4 including the personal-devices conflict |
| T3 Personal data masking | 15/15 detected, 0 leaked into payloads |
| T4 Labour Code checklist | 2/2 violations flagged, 0 false flags, 100% carry the disclaimer |
| T5 Answer / abstain / refuse | 6/6 · 10/10 · 10/10 |

**Note for the report:** this test set was written together with the detection rules, so near-perfect scores are expected
and **do not prove real-world accuracy**. Ask a team member who did not write the code to add 10–20 new cases (different
wording, numbers written as words, tables) and run again. The lower numbers are the honest ones for parts 5 and 7.

## Folder structure

```
app.py                  page navigation, sidebar
ui_common.py            theme CSS, page header, AI label, session state
.streamlit/config.toml  colours, fonts, sidebar theme
views/                  6 Streamlit pages
core/
  parser.py             reads PDF (pdfplumber) / DOCX (python-docx), keeps page + section
  chunking.py           section-based chunks that never cross a heading or page
  retrieval.py          character TF-IDF (default) or multilingual-e5-small + FAISS
  rule_checks.py        numbers, scopes; Labour Code, missing-info and vague-wording checks
  comparison.py         changes between previous and current versions
  contradiction.py      contradictions: rule layer + optional LLM layer
  verification.py       quote verification: verbatim, right page
  llm_client.py         the ONLY place that calls the network; masks PII and logs
  pii_mask.py           masks names, phones, emails, ID numbers
  assistant.py          Q&A with citations, refusals and "not found"
  report_generator.py   CSV + PDF (DejaVu font)
  run_logger.py         SQLite log: runs, LLM calls, review actions
prompts/                versioned prompts
sample_data/            8 synthetic NovaTech documents + roles.json
evaluation/             test_cases.csv, run_eval.py, evaluation_results.csv
scripts/make_sample_data.py   regenerates the sample set
tests/                  unit tests
docs/ARCHITECTURE.md    software architecture diagram
```

## Known limitations

- Scanned PDFs are not supported (no OCR yet); pages without text are skipped with a warning.
- The rule layer knows 7 numeric topics: annual leave, sick leave, leave notice, remote days, weekly hours, probation,
  lunch allowance. To add one, edit `TOPICS` in `core/rule_checks.py`. Rules work for English and Vietnamese text.
- Scopes are detected by keywords (full-time, part-time, managers, engineering, seasonal, warehouse, sales).
- Names are masked only after a title (Mr., Ms., Ông, Bà...) or a "Full name:" label.
- DOCX files have no page numbers, so locations are given by section.
