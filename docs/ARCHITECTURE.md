# DocuMind AI – software architecture

Each module does one job; none is a black box. Only `llm_client.py` calls the network.

```mermaid
flowchart LR
  subgraph UI["Streamlit UI (views/)"]
    V2[2_Documents] --> V3[3_Analysis] --> V4[4_Evidence]
    V5[5_AI_Assistant]
    V6[6_Reports]
  end
  V2 -->|run_analysis| AN[core/analyzer.py]
  AN --> PA[parser.py<br/>pdfplumber, python-docx] --> CH[chunking.py]
  CH --> RE[retrieval.py<br/>TF-IDF or e5 + FAISS]
  CH --> RC[rule_checks.py<br/>numbers, scopes, labour law]
  AN --> CO[comparison.py<br/>version changes]
  AN --> CT[contradiction.py]
  RC --> CT
  RE --> CT
  CT -->|chunk pairs, PII masked| LLM[llm_client.py]
  LLM --> PM[pii_mask.py]
  LLM -->|HTTPS| EXT[(LLM API<br/>or local Ollama)]
  CT --> VF[verification.py<br/>quote verification]
  CO --> VF
  VF --> AN
  V5 --> AS[assistant.py] --> RE
  AS --> LLM
  V6 --> RG[report_generator.py<br/>CSV, PDF]
  AN --> LG[(run_logger.py<br/>SQLite)]
  LLM --> LG
  V3 -->|reviews| LG
  PR[/prompts/*.txt versioned/] --> LLM
  SD[/sample_data/ + evaluation//] --> AN
```

| External file | Role |
|---|---|
| `prompts/*.txt` | Prompts; first line is `version: N`; every LLM call logs its `prompt_id` |
| `data/documind_log.sqlite` | Tables `runs`, `llm_calls` (masked payloads only), `reviews` |
| `data/uploads/` | Files uploaded in the session |
| `evaluation/test_cases.csv` | Ground truth for T1–T5 |

| Network connection | When |
|---|---|
| `api.anthropic.com` / `OPENAI_BASE_URL` | Only in API mode |
| `localhost:11434` (Ollama) | Only in Ollama mode |
| Hugging Face (downloads e5 once) | Only with `DOCUMIND_EMBEDDINGS=e5` |
