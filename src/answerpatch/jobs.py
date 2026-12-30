"""Durable, idempotent background-job lifecycle with lease-based worker ownership."""
from __future__ import annotations
import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy import and_, or_, select, update, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .models import BackgroundJob
class JobStateError(ValueError): pass
def enqueue_job(session: Session, *, workspace_id: int, actor_user_id: int, job_type: str, idempotency_key: str, payload: dict | None = None, max_attempts: int = 3) -> BackgroundJob:
    if not idempotency_key or len(idempotency_key) > 128: raise ValueError("idempotency_key must contain 1-128 characters")
    if not job_type or len(job_type) > 80: raise ValueError("job_type must contain 1-80 characters")
    if max_attempts < 1 or max_attempts > 20: raise ValueError("max_attempts must be between 1 and 20")
    if session.bind.dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:idempotency_key))"), {"idempotency_key": idempotency_key})
    existing = session.scalar(select(BackgroundJob).where(BackgroundJob.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.workspace_id != workspace_id or existing.job_type != job_type: raise JobStateError("idempotency key is already bound to a different job")
        return existing
    job = BackgroundJob(workspace_id=workspace_id, actor_user_id=actor_user_id, job_type=job_type, idempotency_key=idempotency_key, payload=payload or {}, max_attempts=max_attempts)
    try:
        with session.begin_nested():
            session.add(job)
            session.flush()
        return job
    except IntegrityError:
        # A concurrent request may have won the unique-key race after our first lookup.
        existing = session.scalar(select(BackgroundJob).where(BackgroundJob.idempotency_key == idempotency_key))
        if existing is None:
            raise
        if existing.workspace_id != workspace_id or existing.job_type != job_type:
            raise JobStateError("idempotency key is already bound to a different job")
        return existing
def claim_next_job(session: Session) -> tuple[BackgroundJob, str] | None:
    now = datetime.now(timezone.utc)
    statement = select(BackgroundJob).where(BackgroundJob.status == "queued", BackgroundJob.available_at <= now, BackgroundJob.attempts < BackgroundJob.max_attempts).order_by(BackgroundJob.available_at, BackgroundJob.id).limit(1).with_for_update(skip_locked=True)
    job = session.scalar(statement)
    if job is None: return None
    lease = secrets.token_hex(32)
    job.status = "running"; job.attempts += 1; job.locked_at = now; job.lease_token = lease
    session.flush(); return job, lease
def _leased_job(session: Session, job_id: int, lease_token: str) -> BackgroundJob:
    job = session.get(BackgroundJob, job_id)
    if job is None or job.status != "running" or not job.lease_token or not secrets.compare_digest(job.lease_token, lease_token): raise JobStateError("job lease is invalid or no longer active")
    return job
def complete_job(session: Session, job_id: int, lease_token: str) -> BackgroundJob:
    job = _leased_job(session, job_id, lease_token)
    job.status = "completed"; job.locked_at = None; job.lease_token = None; job.last_error = None
    session.flush(); return job
def fail_job(session: Session, job_id: int, lease_token: str, error: str, *, base_delay_seconds: int = 5) -> BackgroundJob:
    job = _leased_job(session, job_id, lease_token)
    job.last_error = error[:4000]; job.locked_at = None; job.lease_token = None
    if job.attempts >= job.max_attempts: job.status = "failed"
    else:
        job.status = "queued"
        delay = min(base_delay_seconds * (2 ** (job.attempts - 1)), 3600)
        job.available_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
    session.flush(); return job
def recover_stale_jobs(session: Session, *, lease_timeout: timedelta = timedelta(minutes=10)) -> int:
    cutoff = datetime.now(timezone.utc) - lease_timeout
    stale = session.scalars(select(BackgroundJob).where(BackgroundJob.status == "running", BackgroundJob.locked_at < cutoff)).all()
    for job in stale:
        job.locked_at = None; job.lease_token = None
        if job.attempts >= job.max_attempts: job.status = "failed"; job.last_error = job.last_error or "Worker lease expired; retry limit reached"
        else: job.status = "queued"; job.available_at = datetime.now(timezone.utc)
    session.flush(); return len(stale)
