from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from answerpatch.database import check_database, make_engine, make_session_factory, session_scope
from answerpatch.models import Base, BackgroundJob, User, Workspace, WorkspaceMembership


def test_sqlite_engine_enables_foreign_keys_and_session_transactions(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    assert check_database(engine)
    with session_scope(factory) as session:
        workspace = Workspace(name="Research", slug="research")
        user = User(email="owner@example.test", password_hash="not-a-real-password-hash")
        session.add_all([workspace, user])
        session.flush()
        session.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
    with factory() as session:
        assert session.scalar(select(Workspace.slug)) == "research"
        assert session.scalar(select(User.email)) == "owner@example.test"
    engine.dispose()


def test_session_scope_rolls_back_on_failure(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'rollback.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with pytest.raises(RuntimeError):
        with session_scope(factory) as session:
            session.add(Workspace(name="Transient", slug="transient"))
            raise RuntimeError("injected failure")
    with factory() as session:
        assert session.scalar(select(Workspace)) is None
    engine.dispose()


def test_membership_and_job_constraints_are_enforced(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'constraints.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with session_scope(factory) as session:
        workspace = Workspace(name="Team", slug="team")
        user = User(email="member@example.test", password_hash="hash")
        session.add_all([workspace, user])
        session.flush()
        session.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="member"))
        session.add(BackgroundJob(workspace_id=workspace.id, actor_user_id=user.id,
                                  job_type="revalidate", idempotency_key="job-1", payload={}))
    with pytest.raises(IntegrityError):
        with session_scope(factory) as session:
            session.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="admin"))
    with factory() as session:
        assert session.scalar(select(BackgroundJob.status)) == "queued"
    engine.dispose()


def test_database_url_rejects_unsupported_dialects():
    from answerpatch.database import database_url
    with pytest.raises(ValueError):
        database_url("mysql://user:pass@localhost/app")

def test_legacy_database_path_is_honored(monkeypatch, tmp_path):
    from answerpatch.database import database_url
    legacy_path = tmp_path / "compatibility.db"
    monkeypatch.delenv("ANSWERPATCH_DATABASE_URL", raising=False)
    monkeypatch.setenv("ANSWERPATCH_DB", str(legacy_path))
    assert database_url().endswith(str(legacy_path))
