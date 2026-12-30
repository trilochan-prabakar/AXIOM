"""Tamper-evident append-only audit chain for V2 events."""
from __future__ import annotations
import hashlib
import json
import sqlite3
from datetime import datetime, timezone

GENESIS = "0" * 64

def canonical_json(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def append_audit_event(db: sqlite3.Connection, answer_id: int | None, event_type: str, payload: dict) -> dict:
    row = db.execute("SELECT event_hash FROM v2_audit_events ORDER BY sequence DESC LIMIT 1").fetchone()
    previous_hash = row["event_hash"] if row else GENESIS
    body = {"answer_id": answer_id, "event_type": event_type, "payload": payload,
            "previous_hash": previous_hash, "sequence": (db.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM v2_audit_events").fetchone()[0]),
            "created_at": datetime.now(timezone.utc).isoformat()}
    event_hash = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
    db.execute("""INSERT INTO v2_audit_events(sequence,answer_id,event_type,payload,previous_hash,event_hash,created_at)
                  VALUES (?,?,?,?,?,?,?)""",
               (body["sequence"], answer_id, event_type, canonical_json(payload), previous_hash, event_hash, body["created_at"]))
    return {**body, "event_hash": event_hash}

def verify_audit_chain(db: sqlite3.Connection) -> dict:
    rows = db.execute("SELECT * FROM v2_audit_events ORDER BY sequence").fetchall()
    previous = GENESIS
    for expected_sequence, row in enumerate(rows, 1):
        if row["sequence"] != expected_sequence:
            return {"valid": False, "checked": expected_sequence - 1, "reason": "sequence_gap"}
        body = {"answer_id": row["answer_id"], "event_type": row["event_type"],
                "payload": json.loads(row["payload"]), "previous_hash": row["previous_hash"],
                "sequence": row["sequence"], "created_at": row["created_at"]}
        actual = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
        if row["previous_hash"] != previous or row["event_hash"] != actual:
            return {"valid": False, "checked": expected_sequence - 1, "reason": "hash_mismatch", "sequence": expected_sequence}
        previous = row["event_hash"]
    return {"valid": True, "checked": len(rows), "head": previous}
