"""Append-only audit log for every query the agent processes."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from src.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    user TEXT,
    question_text TEXT NOT NULL,
    retrieved_clauses TEXT NOT NULL,   -- JSON list
    topic TEXT,
    owner TEXT,
    stakes TEXT,
    confidence REAL,
    answer_text TEXT,
    citations TEXT,                    -- JSON list
    in_corpus INTEGER,
    escalated INTEGER,
    escalation_reason TEXT,
    escalated_to TEXT,
    human_review_status TEXT,
    reviewer TEXT,
    review_timestamp TEXT,
    injection_flagged INTEGER,
    agent_turns INTEGER,
    tool_calls TEXT                    -- JSON list of tool call names, for trace eval
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(SCHEMA)
    return conn


def log_query(record: dict) -> str:
    """Persist one query's full trace. Returns the record id."""
    record_id = record.get("id") or str(uuid.uuid4())
    conn = _connect()
    with conn:
        conn.execute(
            """
            INSERT INTO audit_log (
                id, timestamp, user, question_text, retrieved_clauses,
                topic, owner, stakes, confidence, answer_text, citations,
                in_corpus, escalated, escalation_reason, escalated_to,
                human_review_status, reviewer, review_timestamp,
                injection_flagged, agent_turns, tool_calls
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                record_id,
                record.get("timestamp") or datetime.now(timezone.utc).isoformat(),
                record.get("user", "anonymous"),
                record["question_text"],
                json.dumps(record.get("retrieved_clauses", [])),
                record.get("topic"),
                record.get("owner"),
                record.get("stakes"),
                record.get("confidence"),
                record.get("answer_text"),
                json.dumps(record.get("citations", [])),
                int(bool(record.get("in_corpus"))),
                int(bool(record.get("escalated"))),
                record.get("escalation_reason"),
                record.get("escalated_to"),
                record.get("human_review_status", "n/a"),
                record.get("reviewer"),
                record.get("review_timestamp"),
                int(bool(record.get("injection_flagged"))),
                record.get("agent_turns", 0),
                json.dumps(record.get("tool_calls", [])),
            ),
        )
    conn.close()
    return record_id


def list_records(limit: int = 50) -> list[dict]:
    conn = _connect()
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        d["retrieved_clauses"] = json.loads(d["retrieved_clauses"] or "[]")
        d["citations"] = json.loads(d["citations"] or "[]")
        d["tool_calls"] = json.loads(d["tool_calls"] or "[]")
        out.append(d)
    return out


def mark_reviewed(record_id: str, reviewer: str, decision_note: str = "") -> None:
    conn = _connect()
    with conn:
        conn.execute(
            """UPDATE audit_log SET human_review_status = 'reviewed',
               reviewer = ?, review_timestamp = ? WHERE id = ?""",
            (reviewer, datetime.now(timezone.utc).isoformat(), record_id),
        )
    conn.close()
