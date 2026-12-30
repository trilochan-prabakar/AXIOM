"""Worker execution for durable V3 jobs."""
from __future__ import annotations
import json
import logging
import os
import time
import re
from sqlalchemy import select
from sqlalchemy.orm import Session
from .jobs import claim_next_job, complete_job, fail_job
from .models import Answer, AnswerVersion, BackgroundJob, ClaimOccurrence, Document, DocumentVersion, EvidenceChunk, EvidenceSnapshot, MaintenanceEvent


def _normal(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def _revalidate_answer(session: Session, job: BackgroundJob) -> dict:
    answer_id = int(job.payload["answer_id"])
    answer = session.scalar(select(Answer).where(Answer.id == answer_id, Answer.workspace_id == job.workspace_id))
    if answer is None or answer.current_version_id is None:
        raise ValueError("Answer is missing or does not belong to the job workspace")
    current = session.get(AnswerVersion, answer.current_version_id)
    occurrences = session.scalars(select(ClaimOccurrence).where(ClaimOccurrence.answer_version_id == current.id).order_by(ClaimOccurrence.ordinal)).all()
    outcomes = []
    for occurrence in occurrences:
        snapshot = session.scalar(select(EvidenceSnapshot).where(EvidenceSnapshot.occurrence_id == occurrence.id).order_by(EvidenceSnapshot.id.desc()))
        if snapshot is None:
            occurrence.status = "UNRESOLVED"
            outcomes.append({"ordinal": occurrence.ordinal, "status": "UNRESOLVED", "reason": "No immutable evidence snapshot"})
            continue
        old_chunk = session.get(EvidenceChunk, snapshot.evidence_chunk_id)
        old_version = session.get(DocumentVersion, old_chunk.document_version_id) if old_chunk else None
        document = session.get(Document, old_version.document_id) if old_version else None
        if document is None or document.workspace_id != job.workspace_id:
            occurrence.status = "UNRESOLVED"
            outcomes.append({"ordinal": occurrence.ordinal, "status": "UNRESOLVED", "reason": "Evidence provenance is unavailable"})
            continue
        latest = session.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document.id).order_by(DocumentVersion.version_number.desc()).limit(1))
        if latest is None:
            occurrence.status = "UNRESOLVED"
            outcomes.append({"ordinal": occurrence.ordinal, "status": "UNRESOLVED", "reason": "Latest source version is unavailable"})
            continue
        if latest.id == old_version.id:
            occurrence.status = "UNCHANGED"
            outcomes.append({"ordinal": occurrence.ordinal, "status": "UNCHANGED", "source_version": latest.version_number})
            continue
        latest_chunks = session.scalars(select(EvidenceChunk).where(EvidenceChunk.document_version_id == latest.id).order_by(EvidenceChunk.chunk_index)).all()
        normalized_claim = _normal(occurrence.claim_text)
        match = next((chunk for chunk in latest_chunks if normalized_claim and normalized_claim in _normal(chunk.content)), None)
        if match is None:
            occurrence.status = "UNRESOLVED"
            outcomes.append({"ordinal": occurrence.ordinal, "status": "UNRESOLVED", "source_version": latest.version_number, "reason": "Claim not found verbatim in current source evidence"})
            continue
        occurrence.status = "SUPPORTED"
        session.add(EvidenceSnapshot(occurrence_id=occurrence.id, evidence_chunk_id=match.id, captured_text=match.content, captured_hash=match.content_hash))
        outcomes.append({"ordinal": occurrence.ordinal, "status": "SUPPORTED", "source_version": latest.version_number, "evidence_chunk_id": match.id})
    session.add(MaintenanceEvent(answer_id=answer.id, event_type="V3_REVALIDATION_COMPLETED", payload=json.dumps({"job_id": job.id, "decisions": outcomes}, sort_keys=True)))
    return {"answer_id": answer.id, "decisions": outcomes}


def process_one(session: Session) -> dict | None:
    claimed = claim_next_job(session)
    if claimed is None:
        return None
    job, lease = claimed
    job_id = job.id
    try:
        if job.job_type == "revalidate_answer":
            result = _revalidate_answer(session, job)
        else:
            raise ValueError(f"Unsupported job type: {job.job_type}")
        complete_job(session, job_id, lease)
        return {"job_id": job_id, "status": "completed", "result": result}
    except Exception as exc:
        fail_job(session, job_id, lease, f"{type(exc).__name__}: {exc}")
        return {"job_id": job_id, "status": "failed_or_requeued", "error": str(exc)}


def main() -> None:
    """Run the V3 durable worker until stopped; configure polling via environment."""
    from .database import make_engine, make_session_factory
    from .jobs import recover_stale_jobs
    logging.basicConfig(level=os.getenv("ANSWERPATCH_LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s")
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
            if outcome is None:
                time.sleep(interval)
            else:
                logger.info("Job outcome: %s", outcome)
    except KeyboardInterrupt:
        logger.info("V3 worker stopping")
    finally:
        engine.dispose()
