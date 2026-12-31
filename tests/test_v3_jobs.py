import pytest
from sqlalchemy import select
from answerpatch.database import make_engine, make_session_factory, session_scope
from answerpatch.jobs import JobStateError, claim_next_job, complete_job, enqueue_job, fail_job, recover_stale_jobs
from answerpatch.models import Base, BackgroundJob, User, Workspace
def _setup(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'jobs.db'}"); Base.metadata.create_all(engine); factory = make_session_factory(engine)
    with session_scope(factory) as db:
        user = User(email="worker@example.test", password_hash="hash"); workspace = Workspace(name="Jobs", slug="jobs"); db.add_all([user, workspace]); db.flush(); ids = (user.id, workspace.id)
    return engine, factory, ids
def test_enqueue_is_idempotent_and_rejects_key_reuse(tmp_path):
    engine, factory, (user_id, workspace_id) = _setup(tmp_path)
    with session_scope(factory) as db:
        first = enqueue_job(db, workspace_id=workspace_id, actor_user_id=user_id, job_type="revalidate", idempotency_key="once", payload={"answer_id": 4})
        first_id = first.id
    with session_scope(factory) as db:
        second = enqueue_job(db, workspace_id=workspace_id, actor_user_id=user_id, job_type="revalidate", idempotency_key="once", payload={"answer_id": 4})
        assert second.id == first_id
        with pytest.raises(JobStateError): enqueue_job(db, workspace_id=workspace_id, actor_user_id=user_id, job_type="repair", idempotency_key="once")
    engine.dispose()
def test_claim_requires_lease_and_complete_is_terminal(tmp_path):
    engine, factory, (user_id, workspace_id) = _setup(tmp_path)
    with session_scope(factory) as db: enqueue_job(db, workspace_id=workspace_id, actor_user_id=user_id, job_type="revalidate", idempotency_key="complete")
    with session_scope(factory) as db: job, lease = claim_next_job(db); job_id = job.id; assert job.status == "running" and job.attempts == 1
    with session_scope(factory) as db:
        with pytest.raises(JobStateError): complete_job(db, job_id, "wrong-lease")
        assert complete_job(db, job_id, lease).status == "completed"
    with session_scope(factory) as db: assert claim_next_job(db) is None
    engine.dispose()
def test_failures_retry_with_backoff_then_exhaust(tmp_path):
    engine, factory, (user_id, workspace_id) = _setup(tmp_path)
    with session_scope(factory) as db: enqueue_job(db, workspace_id=workspace_id, actor_user_id=user_id, job_type="ingest", idempotency_key="retry", max_attempts=2)
    with session_scope(factory) as db: job, lease = claim_next_job(db); job_id = job.id; assert fail_job(db, job_id, lease, "transient").status == "queued"
    with session_scope(factory) as db:
        job = db.get(BackgroundJob, job_id); job.available_at = job.created_at
    with session_scope(factory) as db: job, lease = claim_next_job(db); assert job.attempts == 2; assert fail_job(db, job.id, lease, "permanent").status == "failed"
    engine.dispose()
def test_stale_worker_lease_is_recovered(tmp_path):
    engine, factory, (user_id, workspace_id) = _setup(tmp_path)
    with session_scope(factory) as db: enqueue_job(db, workspace_id=workspace_id, actor_user_id=user_id, job_type="revalidate", idempotency_key="stale")
    with session_scope(factory) as db: job, _ = claim_next_job(db); job_id = job.id; job.locked_at = job.created_at.replace(year=job.created_at.year - 1)
    with session_scope(factory) as db: assert recover_stale_jobs(db) == 1
    with session_scope(factory) as db: assert db.get(BackgroundJob, job_id).status == "queued"
    engine.dispose()
