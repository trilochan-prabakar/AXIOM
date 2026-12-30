from __future__ import annotations

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from answerpatch.storage import initialize


def _upgrade(database_url: str, monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_DATABASE_URL", database_url)
    config = Config("alembic.ini")
    command.upgrade(config, "head")


def test_alembic_creates_full_v3_schema_on_empty_sqlite(tmp_path, monkeypatch):
    path = tmp_path / "fresh.db"
    _upgrade(f"sqlite:///{path}", monkeypatch)
    engine = create_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        tables = set(connection.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )).scalars())
    assert {"users", "workspaces", "workspace_memberships", "documents",
            "document_versions", "v2_claims", "v2_evidence_groups",
            "background_jobs", "audit_checkpoints", "alembic_version"} <= tables
    engine.dispose()


def test_alembic_preserves_existing_v1_data_and_adds_workspace_columns(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    initialize(path)
    legacy = create_engine(f"sqlite:///{path}")
    with legacy.begin() as connection:
        connection.execute(text("INSERT INTO documents(name) VALUES ('legacy handbook')"))
        connection.execute(text("INSERT INTO answers(question) VALUES ('legacy question')"))
    legacy.dispose()

    _upgrade(f"sqlite:///{path}", monkeypatch)
    upgraded = create_engine(f"sqlite:///{path}")
    with upgraded.connect() as connection:
        assert connection.execute(text(
            "SELECT name FROM documents WHERE id=1"
        )).scalar_one() == "legacy handbook"
        assert connection.execute(text(
            "SELECT question FROM answers WHERE id=1"
        )).scalar_one() == "legacy question"
        doc_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(documents)"))}
        answer_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(answers)"))}
        assert "workspace_id" in doc_columns
        assert "workspace_id" in answer_columns
        assert connection.execute(text(
            "SELECT workspace_id FROM documents WHERE id=1"
        )).scalar_one() is None
    upgraded.dispose()
