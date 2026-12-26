"""SQLite audit log (NFR4): every run, every LLM call, every review decision.

Only masked payloads are stored, never the raw document text.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "documind_log.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, started_at TEXT, settings TEXT, documents TEXT,
  n_findings INTEGER, duration_s REAL, app_version TEXT
);
CREATE TABLE IF NOT EXISTS llm_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, at TEXT, provider TEXT, model TEXT,
  prompt_id TEXT, payload_sha256 TEXT, payload_masked TEXT, latency_s REAL, error TEXT
);
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, finding_id TEXT, status TEXT,
  reviewer TEXT, at TEXT
);
"""
APP_VERSION = "0.1.0"


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class RunLogger:
    def __init__(self, path: str | Path = DB_PATH):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.executescript(SCHEMA)

    def new_run_id(self) -> str:
        return time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]

    def log_run(self, run_id: str, settings: dict, documents: list[dict], n_findings: int, duration: float):
        self.conn.execute(
            "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?)",
            (run_id, _now(), json.dumps(settings, ensure_ascii=False),
             json.dumps(documents, ensure_ascii=False), n_findings, duration, APP_VERSION))
        self.conn.commit()

    def log_llm_call(self, run_id, provider, model, prompt_id, payload_masked, latency, error=""):
        self.conn.execute(
            "INSERT INTO llm_calls (run_id, at, provider, model, prompt_id, payload_sha256, payload_masked, latency_s, error)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, _now(), provider, model, prompt_id,
             hashlib.sha256(payload_masked.encode()).hexdigest(), payload_masked, latency, error))
        self.conn.commit()

    def log_review(self, run_id: str, finding_id: str, status: str, reviewer: str):
        self.conn.execute("INSERT INTO reviews (run_id, finding_id, status, reviewer, at) VALUES (?,?,?,?,?)",
                          (run_id, finding_id, status, reviewer, _now()))
        self.conn.commit()

    def recent_runs(self, limit: int = 20):
        cur = self.conn.execute(
            "SELECT run_id, started_at, n_findings, duration_s, settings FROM runs ORDER BY started_at DESC LIMIT ?",
            (limit,))
        return cur.fetchall()
