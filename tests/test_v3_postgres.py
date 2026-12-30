import os, secrets
import pytest
from sqlalchemy import select
from answerpatch.auth import create_session, create_user, resolve_session
from answerpatch.database import check_database, make_engine, make_session_factory, session_scope
from answerpatch.jobs import claim_next_job, complete_job, enqueue_job
from answerpatch.models import BackgroundJob, User, Workspace

URL = os.getenv("ANSWERPATCH_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL.startswith(("postgresql://", "postgresql+psycopg://")), reason="PostgreSQL integration runs in CI")


def test_postgresql_transactions_authentication_and_durable_jobs():
    engine = make_engine(URL)
    factory = make_session_factory(engine)
    slug = "ci-" + secrets.token_hex(8)
    with session_scope(factory) as db:
        workspace = Workspace(name="PostgreSQL CI", slug=slug)
        db.add(workspace)
        db.flush()
        user = create_user(db, slug + "@example.test", "postgres-integration-password")
        token, _ = create_session(db, user)
        job = enqueue_job(db, workspace_id=workspace.id, actor_user_id=user.id, job_type="ci-check", idempotency_key=slug)
        workspace_id, user_id, job_id = workspace.id, user.id, job.id

    assert check_database(engine)
    with session_scope(factory) as db:
        assert resolve_session(db, token).id == user_id
        claimed, lease = claim_next_job(db)
        assert claimed.id == job_id and claimed.status == "running"
        assert complete_job(db, job_id, lease).status == "completed"

    with factory() as db:
        assert db.scalar(select(BackgroundJob.status).where(BackgroundJob.id == job_id)) == "completed"
        db.delete(db.get(BackgroundJob, job_id))
        db.delete(db.get(Workspace, workspace_id))
        db.delete(db.get(User, user_id))
        db.commit()
    engine.dispose()
