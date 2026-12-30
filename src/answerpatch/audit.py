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


# V3 PostgreSQL-backed workspace audit chain and signed checkpoints.
import hmac
import os
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from .models import V3AuditCheckpoint, V3AuditEvent

GENESIS_HASH = "0" * 64


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")


def _event_hash(workspace_id: int, sequence: int, actor_user_id: int | None,
                event_type: str, entity_type: str, entity_id: int | None,
                payload_hash: str, previous_hash: str) -> str:
    material = {
        "workspace_id": workspace_id,
        "sequence": sequence,
        "actor_user_id": actor_user_id,
        "event_type": event_type,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "payload_hash": payload_hash,
        "previous_hash": previous_hash,
    }
    return hashlib.sha256(_canonical(material)).hexdigest()


def append_v3_audit_event(
    session: Session,
    *,
    workspace_id: int,
    actor_user_id: int | None,
    event_type: str,
    entity_type: str,
    entity_id: int | None,
    payload: dict | None = None,
) -> V3AuditEvent:
    """Append an event under a workspace-scoped transaction lock."""
    if session.bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"answerpatch:audit:{workspace_id}"},
        )
    previous = session.scalar(
        select(V3AuditEvent)
        .where(V3AuditEvent.workspace_id == workspace_id)
        .order_by(V3AuditEvent.sequence.desc())
        .limit(1)
        .with_for_update()
    )
    sequence = previous.sequence + 1 if previous else 1
    previous_hash = previous.event_hash if previous else GENESIS_HASH
    safe_payload = payload or {}
    payload_hash = hashlib.sha256(_canonical(safe_payload)).hexdigest()
    event_hash = _event_hash(
        workspace_id, sequence, actor_user_id, event_type,
        entity_type, entity_id, payload_hash, previous_hash,
    )
    event = V3AuditEvent(
        workspace_id=workspace_id,
        sequence=sequence,
        actor_user_id=actor_user_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=safe_payload,
        payload_hash=payload_hash,
        previous_hash=previous_hash,
        event_hash=event_hash,
    )
    session.add(event)
    session.flush()
    return event


def verify_v3_audit_chain(session: Session, workspace_id: int) -> dict:
    events = session.scalars(
        select(V3AuditEvent)
        .where(V3AuditEvent.workspace_id == workspace_id)
        .order_by(V3AuditEvent.sequence)
    ).all()
    previous_hash = GENESIS_HASH
    for expected_sequence, event in enumerate(events, start=1):
        if event.sequence != expected_sequence:
            return {"valid": False, "checked": expected_sequence - 1, "reason": "sequence_gap", "event_id": event.id}
        actual_payload_hash = hashlib.sha256(_canonical(event.payload)).hexdigest()
        if actual_payload_hash != event.payload_hash:
            return {"valid": False, "checked": expected_sequence - 1, "reason": "payload_hash_mismatch", "event_id": event.id}
        expected_hash = _event_hash(
            event.workspace_id, event.sequence, event.actor_user_id,
            event.event_type, event.entity_type, event.entity_id,
            actual_payload_hash, previous_hash,
        )
        if event.previous_hash != previous_hash or event.event_hash != expected_hash:
            return {"valid": False, "checked": expected_sequence - 1, "reason": "chain_hash_mismatch", "event_id": event.id}
        previous_hash = event.event_hash
    return {"valid": True, "checked": len(events), "head": previous_hash}



def create_v3_audit_checkpoint(session: Session, workspace_id: int) -> V3AuditCheckpoint:
    key = os.getenv("ANSWERPATCH_AUDIT_SIGNING_KEY", "")
    if len(key) < 32:
        raise RuntimeError("ANSWERPATCH_AUDIT_SIGNING_KEY must contain at least 32 characters")
    if session.bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"answerpatch:checkpoint:{workspace_id}"},
        )
    chain = verify_v3_audit_chain(session, workspace_id)
    if not chain["valid"]:
        raise ValueError("Cannot checkpoint an invalid audit chain")
    sequence = chain["checked"]
    existing = session.scalar(
        select(V3AuditCheckpoint).where(
            V3AuditCheckpoint.workspace_id == workspace_id,
            V3AuditCheckpoint.sequence == sequence,
        )
    )
    if existing is not None:
        return existing
    message = f"{workspace_id}:{sequence}:{chain['head']}".encode("utf-8")
    signature = hmac.new(key.encode("utf-8"), message, hashlib.sha256).hexdigest()
    checkpoint = V3AuditCheckpoint(
        workspace_id=workspace_id,
        sequence=sequence,
        chain_hash=chain["head"],
        signature=signature,
        key_id=os.getenv("ANSWERPATCH_AUDIT_KEY_ID", "default"),
    )
    session.add(checkpoint)
    session.flush()
    return checkpoint


def verify_v3_audit_checkpoints(session: Session, workspace_id: int) -> dict:
    key = os.getenv("ANSWERPATCH_AUDIT_SIGNING_KEY", "")
    if len(key) < 32:
        raise RuntimeError("ANSWERPATCH_AUDIT_SIGNING_KEY must contain at least 32 characters")
    checkpoints = session.scalars(
        select(V3AuditCheckpoint)
        .where(V3AuditCheckpoint.workspace_id == workspace_id)
        .order_by(V3AuditCheckpoint.sequence)
    ).all()
    verified = []
    for checkpoint in checkpoints:
        message = f"{workspace_id}:{checkpoint.sequence}:{checkpoint.chain_hash}".encode("utf-8")
        expected = hmac.new(key.encode("utf-8"), message, hashlib.sha256).hexdigest()
        event = session.scalar(select(V3AuditEvent).where(
            V3AuditEvent.workspace_id == workspace_id,
            V3AuditEvent.sequence == checkpoint.sequence,
        )) if checkpoint.sequence else None
        chain_anchor_valid = (
            checkpoint.chain_hash == GENESIS_HASH if checkpoint.sequence == 0
            else event is not None and event.event_hash == checkpoint.chain_hash
        )
        verified.append({
            "sequence": checkpoint.sequence,
            "valid": hmac.compare_digest(expected, checkpoint.signature) and chain_anchor_valid,
            "key_id": checkpoint.key_id,
            "external_reference": checkpoint.external_reference,
        })
    chain_status = verify_v3_audit_chain(session, workspace_id)
    return {
        "valid": chain_status["valid"] and all(item["valid"] for item in verified),
        "checked": len(verified),
        "chain": chain_status,
        "checkpoints": verified,
    }
