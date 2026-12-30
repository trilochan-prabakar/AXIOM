"""SQLite persistence. Version and event rows are append-only by application design."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS documents (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS document_versions (
 id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id),
 version_number INTEGER NOT NULL, content_hash TEXT NOT NULL, content TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(document_id, version_number),
 
);
CREATE TABLE IF NOT EXISTS evidence_chunks (
 id INTEGER PRIMARY KEY, document_version_id INTEGER NOT NULL REFERENCES document_versions(id),
 chunk_index INTEGER NOT NULL, content TEXT NOT NULL, content_hash TEXT NOT NULL,
 UNIQUE(document_version_id, chunk_index)
);
CREATE TABLE IF NOT EXISTS answers (
 id INTEGER PRIMARY KEY, question TEXT NOT NULL, current_version_id INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS answer_versions (
 id INTEGER PRIMARY KEY, answer_id INTEGER NOT NULL REFERENCES answers(id),
 version_number INTEGER NOT NULL, answer_text TEXT NOT NULL, parent_version_id INTEGER,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(answer_id, version_number)
);
CREATE TABLE IF NOT EXISTS claims (
 id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS claim_occurrences (
 id INTEGER PRIMARY KEY, claim_id INTEGER NOT NULL REFERENCES claims(id),
 answer_version_id INTEGER NOT NULL REFERENCES answer_versions(id),
 claim_text TEXT NOT NULL, ordinal INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'SUPPORTED',
 UNIQUE(answer_version_id, ordinal)
);
CREATE TABLE IF NOT EXISTS evidence_snapshots (
 id INTEGER PRIMARY KEY, occurrence_id INTEGER NOT NULL REFERENCES claim_occurrences(id),
 evidence_chunk_id INTEGER NOT NULL REFERENCES evidence_chunks(id),
 captured_text TEXT NOT NULL, captured_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS maintenance_events (
 id INTEGER PRIMARY KEY, answer_id INTEGER NOT NULL REFERENCES answers(id),
 event_type TEXT NOT NULL, payload TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_occurrence_claim ON claim_occurrences(claim_id);
CREATE INDEX IF NOT EXISTS idx_snapshot_chunk ON evidence_snapshots(evidence_chunk_id);
CREATE INDEX IF NOT EXISTS idx_versions_document ON document_versions(document_id, version_number);
CREATE INDEX IF NOT EXISTS idx_documents_name ON documents(name);
CREATE INDEX IF NOT EXISTS idx_events_answer ON maintenance_events(answer_id, id);

-- Historical evidence and version records are immutable at the database boundary.
CREATE TRIGGER IF NOT EXISTS immutable_document_versions_update
BEFORE UPDATE ON document_versions BEGIN SELECT RAISE(ABORT, 'document versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_document_versions_delete
BEFORE DELETE ON document_versions BEGIN SELECT RAISE(ABORT, 'document versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_evidence_chunks_update
BEFORE UPDATE ON evidence_chunks BEGIN SELECT RAISE(ABORT, 'evidence chunks are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_evidence_chunks_delete
BEFORE DELETE ON evidence_chunks BEGIN SELECT RAISE(ABORT, 'evidence chunks are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_answer_versions_update
BEFORE UPDATE ON answer_versions BEGIN SELECT RAISE(ABORT, 'answer versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_answer_versions_delete
BEFORE DELETE ON answer_versions BEGIN SELECT RAISE(ABORT, 'answer versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_evidence_snapshots_update
BEFORE UPDATE ON evidence_snapshots BEGIN SELECT RAISE(ABORT, 'evidence snapshots are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_evidence_snapshots_delete
BEFORE DELETE ON evidence_snapshots BEGIN SELECT RAISE(ABORT, 'evidence snapshots are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_maintenance_events_update
BEFORE UPDATE ON maintenance_events BEGIN SELECT RAISE(ABORT, 'maintenance events are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_maintenance_events_delete
BEFORE DELETE ON maintenance_events BEGIN SELECT RAISE(ABORT, 'maintenance events are immutable'); END;
"""


def connect(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(path: str | Path) -> None:
    with connect(path) as db:
        db.executescript(SCHEMA)
