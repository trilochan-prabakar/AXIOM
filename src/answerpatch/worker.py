"""Worker execution for durable V3 jobs."""
from __future__ import annotations
import json
import logging
import os
import re
import time
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from .jobs import claim_next_job, complete_job, fail_job, recover_stale_jobs
from .audit import append_v3_audit_event
from .validation import validate_claim_against_any
from .models import (
    Answer, AnswerVersion, BackgroundJob, ClaimOccurrence, Document,
    DocumentVersion, EvidenceChunk, EvidenceSnapshot, MaintenanceEvent, User,
)


def _normal(value: str) -> str:
    without_citations = re.sub(r"\[E\d+\]", "", value, flags=re.IGNORECASE)
    return " ".join(re.findall(r"[a-z0-9]+", without_citations.lower()))


def _revalidate_answer(session: Session, job: BackgroundJob) -> dict:
    answer_id = int(job.payload["answer_id"])
    answer = session.scalar(select(Answer).where(
        Answer.id == answer_id, Answer.workspace_id == job.workspace_id
    ))
    if answer is None or answer.current_version_id is None:
        raise ValueError("Answer is missing or does not belong to the job workspace")
    current = session.get(AnswerVersion, answer.current_version_id)
    occurrences = session.scalars(
        select(ClaimOccurrence)
        .where(ClaimOccurrence.answer_version_id == current.id)
        .order_by(ClaimOccurrence.ordinal)
    ).all()

    # Revalidation creates a new immutable answer version; historical claim states are untouched.
    next_version = AnswerVersion(
        answer_id=answer.id,
        version_number=current.version_number + 1,
        answer_text=current.answer_text,
        parent_version_id=current.id,
    )
    session.add(next_version)
    session.flush()
    outcomes = []

    for occurrence in occurrences:
        snapshot = session.scalar(
            select(EvidenceSnapshot)
            .where(EvidenceSnapshot.occurrence_id == occurrence.id)
            .order_by(EvidenceSnapshot.id.desc())
        )
        status = "UNRESOLVED"
        selected_snapshot = snapshot
        reason = "No immutable evidence snapshot"

        if snapshot is not None:
            old_chunk = session.get(EvidenceChunk, snapshot.evidence_chunk_id)
            old_version = session.get(DocumentVersion, old_chunk.document_version_id) if old_chunk else None
            document = session.get(Document, old_version.document_id) if old_version else None

            if document is None or document.workspace_id != job.workspace_id:
                reason = "Evidence provenance is unavailable"
            else:
                latest = session.scalar(
                    select(DocumentVersion)
                    .where(DocumentVersion.document_id == document.id)
                    .order_by(DocumentVersion.version_number.desc())
                    .limit(1)
                )
                if latest is None:
                    reason = "Latest source version is unavailable"
                elif latest.id == old_version.id:
                    status = "UNCHANGED"
                    reason = "Supporting source version is current"
                else:
                    latest_chunks = session.scalars(
                        select(EvidenceChunk)
                        .where(EvidenceChunk.document_version_id == latest.id)
                        .order_by(EvidenceChunk.chunk_index)
                    ).all()
                    evaluations = [
                        (chunk, validate_claim_against_any(occurrence.claim_text, [chunk.content]))
                        for chunk in latest_chunks
                    ]
                    supported_match = next(
                        ((chunk, validation) for chunk, validation in evaluations
                         if validation["status"] == "SUPPORTED"),
                        None,
                    )
                    if supported_match is not None:
                        match, validation = supported_match
                        status = "SUPPORTED"
                        reason = "Claim passed current-source evidence validation"
                        selected_snapshot = EvidenceSnapshot(
                            occurrence_id=0,
                            evidence_chunk_id=match.id,
                            captured_text=match.content,
                            captured_hash=match.content_hash,
                        )
                    else:
                        reason = "Claim did not pass validation against current source evidence"

        new_occurrence = ClaimOccurrence(
            claim_id=occurrence.claim_id,
            answer_version_id=next_version.id,
            claim_text=occurrence.claim_text,
            ordinal=occurrence.ordinal,
            status=status,
        )
        session.add(new_occurrence)
        session.flush()
        if selected_snapshot is not None:
            if selected_snapshot.occurrence_id == 0:
                selected_snapshot.occurrence_id = new_occurrence.id
                session.add(selected_snapshot)
            else:
                session.add(EvidenceSnapshot(
                    occurrence_id=new_occurrence.id,
                    evidence_chunk_id=selected_snapshot.evidence_chunk_id,
                    captured_text=selected_snapshot.captured_text,
                    captured_hash=selected_snapshot.captured_hash,
                ))
        outcomes.append({
            "ordinal": occurrence.ordinal,
            "status": status,
            "reason": reason,
        })

    answer.current_version_id = next_version.id
    append_v3_audit_event(
        session, workspace_id=job.workspace_id, actor_user_id=job.actor_user_id,
        event_type="ANSWER_REVALIDATED", entity_type="answer", entity_id=answer.id,
        payload={"job_id": job.id, "answer_version": next_version.version_number, "decisions": outcomes},
    )
    session.add(MaintenanceEvent(
        answer_id=answer.id,
        event_type="V3_REVALIDATION_COMPLETED",
        payload=json.dumps({
            "job_id": job.id,
            "answer_version": next_version.version_number,
            "decisions": outcomes,
        }, sort_keys=True),
    ))
    return {"answer_id": answer.id, "answer_version": next_version.version_number, "decisions": outcomes}


def _ingest_document(session: Session, job: BackgroundJob) -> dict:
    """Extract a persisted upload in an isolated process, then commit a source version."""
    upload_root = Path(os.getenv("ANSWERPATCH_UPLOAD_DIR", "/tmp/answerpatch-uploads")).resolve()
    supplied_path = Path(str(job.payload.get("file_path", "")))
    if not supplied_path.is_absolute():
        raise ValueError("Upload job path must be absolute")
    if supplied_path.is_symlink() or not supplied_path.name.startswith("upload-"):
        raise ValueError("Upload job file is not a staged regular upload")
    path = supplied_path.resolve(strict=True)
    try:
        path.relative_to(upload_root)
    except ValueError as exc:
        raise ValueError("Upload job path escaped the configured upload directory") from exc
    if not path.is_file():
        raise ValueError("Upload job file is unavailable or unsafe")
    suffix = str(job.payload.get("suffix", "")).lower()
    if suffix not in {".txt", ".md", ".pdf", ".docx"} or path.suffix.lower() != suffix:
        raise ValueError("Upload job file type does not match its metadata")
    from .parser import read_document_isolated
    content = read_document_isolated(path)
    if len(content) > 2_000_000:
        raise ValueError("Extracted document text exceeds the 2,000,000 character limit")
    user = session.get(User, job.actor_user_id)
    if user is None or not user.is_active:
        raise ValueError("Upload actor is missing or inactive")
    from .api import V3DocumentCreateRequest, v3_create_document
    name = str(job.payload.get("document_name", "")).strip()[:200]
    if not name:
        raise ValueError("Upload job document name is blank")
    return v3_create_document(job.workspace_id, V3DocumentCreateRequest(name=name, content=content), user, session)


def cleanup_terminal_ingest_files(session: Session) -> int:
    """Delete persisted upload bytes only after their durable job is terminal."""
    root = Path(os.getenv("ANSWERPATCH_UPLOAD_DIR", "/tmp/answerpatch-uploads")).resolve()
    jobs = session.scalars(select(BackgroundJob).where(
        BackgroundJob.job_type == "ingest_document", BackgroundJob.status.in_(("completed", "failed"))
    )).all()
    cleaned = 0
    for job in jobs:
        payload = dict(job.payload or {})
        raw_path = payload.pop("file_path", None)
        if raw_path:
            candidate = Path(raw_path).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                continue
            candidate.unlink(missing_ok=True)
            cleaned += 1
            job.payload = payload
    return cleaned

def process_one(session: Session) -> dict | None:
    claimed = claim_next_job(session)
    if claimed is None:
        return None
    job, lease = claimed
    job_id = job.id
    try:
        with session.begin_nested():
            if job.job_type == "revalidate_answer":
                result = _revalidate_answer(session, job)
            elif job.job_type == "ingest_document":
                result = _ingest_document(session, job)
            else:
                raise ValueError(f"Unsupported job type: {job.job_type}")
            complete_job(session, job_id, lease)
        return {"job_id": job_id, "status": "completed", "result": result}
    except Exception as exc:
        # The savepoint rolls back all partial answer/evidence writes before retry metadata is recorded.
        fail_job(session, job_id, lease, f"{type(exc).__name__}: {exc}")
        return {"job_id": job_id, "status": "failed_or_requeued", "error": str(exc)}


def main() -> None:
    """Run the V3 durable worker until stopped; configure polling via environment."""
    from .database import make_engine, make_session_factory
    logging.basicConfig(
        level=os.getenv("ANSWERPATCH_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger = logging.getLogger("answerpatch.worker")
    interval = max(0.25, float(os.getenv("ANSWERPATCH_WORKER_POLL_SECONDS", "2")))
    engine = make_engine()
    factory = make_session_factory(engine)
    logger.info("V3 worker started")
    try:
        while True:
            with factory() as session:
                recovered = recover_stale_jobs(session)
                session.commit()
            if recovered:
                logger.warning("Recovered %s stale job leases", recovered)
            with factory() as session:
                outcome = process_one(session)
                session.commit()
            with factory() as session:
                cleaned = cleanup_terminal_ingest_files(session)
                session.commit()
            if cleaned:
                logger.info("Cleaned %s terminal upload files", cleaned)
            if outcome is None:
                time.sleep(interval)
            else:
                logger.info("Job outcome: %s", outcome)
    except KeyboardInterrupt:
        logger.info("V3 worker stopping")
    finally:
        engine.dispose()
