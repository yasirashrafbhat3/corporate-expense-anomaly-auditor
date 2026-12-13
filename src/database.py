"""SQLite persistence layer for audit history."""
from __future__ import annotations
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "audit_history.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT NOT NULL,
    source_path  TEXT,
    total_rows   INTEGER,
    flagged_rows INTEGER,
    summary_json TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    level      TEXT NOT NULL,
    message    TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);
"""

def _connect(db_path=None):
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn

def persist_run(result, db_path=None):
    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO runs (created_at, source_path, total_rows, flagged_rows, summary_json) VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"),
             result.source_path or "<memory>",
             int(result.summary.get("total_transactions", 0)),
             int(result.summary.get("flagged_transactions", 0)),
             json.dumps(result.summary, default=str)),
        )
        run_id = cur.lastrowid
        for note in result.notes:
            cur.execute(
                "INSERT INTO audit_log (run_id, created_at, level, message) VALUES (?, ?, ?, ?)",
                (run_id, datetime.now(timezone.utc).isoformat(timespec="seconds"), "INFO", str(note)),
            )
        conn.commit()
        return run_id
    finally:
        conn.close()

def list_runs(limit=20, db_path=None):
    conn = _connect(db_path)
    try:
        return pd.read_sql_query(
            "SELECT run_id, created_at, source_path, total_rows, flagged_rows FROM runs ORDER BY run_id DESC LIMIT ?",
            conn, params=(limit,),
        )
    finally:
        conn.close()

def load_run_log(run_id, db_path=None):
    conn = _connect(db_path)
    try:
        return pd.read_sql_query(
            "SELECT created_at, level, message FROM audit_log WHERE run_id = ? ORDER BY log_id",
            conn, params=(run_id,),
        )
    finally:
        conn.close()
