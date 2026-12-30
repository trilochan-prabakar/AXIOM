import os
import secrets
import pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import delete, select
from answerpatch.auth import create_session, create_user, resolve_session
from answerpatch.audit import verify_v3_audit_chain
from answerpatch.database import check_database, make_engine, make_session_factory, session_scope
from answerpatch.jobs import enqueue_job
from answerpatch.models import (
    Answer, AnswerVersion, BackgroundJob, Claim, ClaimOccurrence, Document,
    DocumentVersion, EvidenceChunk, EvidenceSnapshot, MaintenanceEvent,
    User, UserSession, Workspace, WorkspaceMembership,
    V2Claim, V2ClaimVersion, V2ClaimOccurrence, V2ClaimLineage,
    V2EvidenceGroup, V2EvidenceGroupMember, V2ClaimValidation,
)
from answerpatch.worker import process_one

URL = os.getenv("ANSWERPATCH_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(
    not URL.startswith(("postgresql://", "postgresql+psycopg://")),
    reason="PostgreSQL integration runs in CI",
)


def test_postgresql_end_to_end_v3_workspace_rag_jobs_and_repair():
    from answerpatch.api import (
        V3AskRequest, V3DocumentCreateRequest, V3RepairRequest,
        v3_approve_repair, v3_create_answer, v3_create_document,
    )

    engine = make_engine(URL)
    factory = make_session_factory(engine)
    slug = "ci-" + secrets.token_hex(8)
    with session_scope(factory) as db:
        workspace = Workspace(name="PostgreSQL CI", slug=slug)
        db.add(workspace)
        db.flush()
        user = create_user(db, slug + "@example.test", "postgres-integration-password")
        token, _ = create_session(db, user)
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        workspace_id, user_id = workspace.id, user.id

    assert check_database(engine)
    with session_scope(factory) as db:
        user = db.get(User, user_id)
        assert resolve_session(db, token).id == user_id
        original = v3_create_document(
            workspace_id,
            V3DocumentCreateRequest(name="policy.md", content="Retention is 30 days."),
            user,
            db,
        )
        answer = v3_create_answer(
            workspace_id, V3AskRequest(question="What is the retention period?"),
            user, db,
        )
        assert answer["status"] == "ANSWERED_EXTRACTIVELY"
        answer_id = answer["answer_id"]
        v3_create_document(
            workspace_id,
            V3DocumentCreateRequest(name="policy.md", content="Retention is 45 days."),
            user,
            db,
        )
        enqueue_job(
            db, workspace_id=workspace_id, actor_user_id=user_id,
            job_type="revalidate_answer", idempotency_key=slug + "-revalidate",
            payload={"answer_id": answer_id},
        )

    with session_scope(factory) as db:
        outcome = process_one(db)
        assert outcome["status"] == "completed"
        assert outcome["result"]["decisions"][0]["status"] == "UNRESOLVED"

    with session_scope(factory) as db:
        user = db.get(User, user_id)
        repaired = v3_approve_repair(
            workspace_id,
            answer_id,
            V3RepairRequest(
                claim_ordinal=0,
                document_id=original["document_id"],
                replacement_text="Retention is 45 days.",
            ),
            user,
            db,
        )
        assert repaired["status"] == "REPAIR_COMMITTED"
        assert "Retention is 45 days." in repaired["answer"]
        chain = verify_v3_audit_chain(db, workspace_id)
        assert chain["valid"] is True
        assert chain["checked"] >= 4
        assert db.scalar(select(BackgroundJob.status).where(
            BackgroundJob.idempotency_key == slug + "-revalidate"
        )) == "completed"

    with session_scope(factory) as db:
        # Clean up this isolated CI fixture in foreign-key order.
        answer_ids = select(Answer.id).where(Answer.workspace_id == workspace_id)
        version_ids = select(AnswerVersion.id).where(AnswerVersion.answer_id.in_(answer_ids))
        occurrence_ids = select(ClaimOccurrence.id).where(ClaimOccurrence.answer_version_id.in_(version_ids))
        db.execute(delete(EvidenceSnapshot).where(EvidenceSnapshot.occurrence_id.in_(occurrence_ids)))
        v2_occurrence_ids = select(V2ClaimOccurrence.id).where(V2ClaimOccurrence.answer_version_id.in_(version_ids))
        v2_claim_version_ids = select(V2ClaimVersion.id).where(V2ClaimVersion.id.in_(
            select(V2ClaimOccurrence.v2_claim_version_id).where(V2ClaimOccurrence.id.in_(v2_occurrence_ids))
        ))
        v2_group_ids = select(V2EvidenceGroup.id).where(V2EvidenceGroup.claim_occurrence_id.in_(v2_occurrence_ids))
        db.execute(delete(V2ClaimValidation).where(V2ClaimValidation.claim_occurrence_id.in_(v2_occurrence_ids)))
        db.execute(delete(V2EvidenceGroupMember).where(V2EvidenceGroupMember.group_id.in_(v2_group_ids)))
        db.execute(delete(V2EvidenceGroup).where(V2EvidenceGroup.id.in_(v2_group_ids)))
        db.execute(delete(V2ClaimLineage).where(V2ClaimLineage.answer_id.in_(answer_ids)))
        db.execute(delete(V2ClaimOccurrence).where(V2ClaimOccurrence.id.in_(v2_occurrence_ids)))
        db.execute(delete(V2ClaimVersion).where(V2ClaimVersion.id.in_(v2_claim_version_ids)))
        v2_claim_ids = select(V2Claim.id).where(V2Claim.answer_id.in_(answer_ids))
        db.execute(delete(V2Claim).where(V2Claim.id.in_(v2_claim_ids)))
        db.execute(delete(MaintenanceEvent).where(MaintenanceEvent.answer_id.in_(answer_ids)))
        claim_ids = select(ClaimOccurrence.claim_id).where(ClaimOccurrence.answer_version_id.in_(version_ids))
        db.execute(delete(ClaimOccurrence).where(ClaimOccurrence.answer_version_id.in_(version_ids)))
        db.execute(delete(Claim).where(Claim.id.in_(claim_ids)))
        db.execute(delete(AnswerVersion).where(AnswerVersion.answer_id.in_(answer_ids)))
        db.execute(delete(Answer).where(Answer.workspace_id == workspace_id))
        document_ids = select(Document.id).where(Document.workspace_id == workspace_id)
        document_version_ids = select(DocumentVersion.id).where(DocumentVersion.document_id.in_(document_ids))
        db.execute(delete(EvidenceChunk).where(EvidenceChunk.document_version_id.in_(document_version_ids)))
        db.execute(delete(DocumentVersion).where(DocumentVersion.document_id.in_(document_ids)))
        db.execute(delete(Document).where(Document.workspace_id == workspace_id))
        db.execute(delete(BackgroundJob).where(BackgroundJob.workspace_id == workspace_id))
        db.execute(delete(UserSession).where(UserSession.user_id == user_id))
        db.execute(delete(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id))
        db.execute(delete(Workspace).where(Workspace.id == workspace_id))
        db.execute(delete(User).where(User.id == user_id))
    engine.dispose()


def test_postgresql_concurrent_job_enqueue_is_idempotent():
    from answerpatch.jobs import enqueue_job
    engine = make_engine(URL)
    factory = make_session_factory(engine)
    slug = "race-" + secrets.token_hex(8)
    with session_scope(factory) as db:
        workspace = Workspace(name="Race", slug=slug)
        user = create_user(db, slug + "@example.test", "postgres-integration-password")
        db.add(workspace)
        db.flush()
        workspace_id, user_id = workspace.id, user.id

    barrier = Barrier(2)

    def enqueue():
        with session_scope(factory) as db:
            barrier.wait(timeout=10)
            job = enqueue_job(
                db,
                workspace_id=workspace_id,
                actor_user_id=user_id,
                job_type="race-check",
                idempotency_key=slug + "-same-key",
                payload={"value": 1},
            )
            return job.id

    with ThreadPoolExecutor(max_workers=2) as pool:
        job_ids = list(pool.map(lambda _: enqueue(), range(2)))
    assert job_ids[0] == job_ids[1]

    with session_scope(factory) as db:
        count = db.scalar(select(BackgroundJob.id).where(
            BackgroundJob.idempotency_key == slug + "-same-key"
        ))
        assert count == job_ids[0]
        db.execute(delete(BackgroundJob).where(BackgroundJob.id == count))
        db.execute(delete(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id))
        db.execute(delete(Workspace).where(Workspace.id == workspace_id))
        db.execute(delete(User).where(User.id == user_id))
    engine.dispose()


def test_postgresql_concurrent_document_version_allocation_is_idempotent():
    from answerpatch.api import V3DocumentCreateRequest, v3_create_document
    engine = make_engine(URL)
    factory = make_session_factory(engine)
    slug = "doc-race-" + secrets.token_hex(8)
    with session_scope(factory) as db:
        workspace = Workspace(name="Document Race", slug=slug)
        user = create_user(db, slug + "@example.test", "postgres-integration-password")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        workspace_id, user_id = workspace.id, user.id

    barrier = Barrier(2)

    def create_version():
        with session_scope(factory) as db:
            user = db.get(User, user_id)
            barrier.wait(timeout=10)
            result = v3_create_document(
                workspace_id,
                V3DocumentCreateRequest(name="same.md", content="The exact same document body."),
                user,
                db,
            )
            return result["document_id"], result["version_id"], result["version_number"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: create_version(), range(2)))
    assert results[0] == results[1]
    with session_scope(factory) as db:
        document = db.get(Document, results[0][0])
        versions = db.scalars(select(DocumentVersion).where(
            DocumentVersion.document_id == document.id
        )).all()
        assert len(versions) == 1
        db.execute(delete(EvidenceChunk).where(EvidenceChunk.document_version_id == versions[0].id))
        db.execute(delete(DocumentVersion).where(DocumentVersion.document_id == document.id))
        db.execute(delete(Document).where(Document.id == document.id))
        db.execute(delete(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id))
        db.execute(delete(Workspace).where(Workspace.id == workspace_id))
        db.execute(delete(User).where(User.id == user_id))
    engine.dispose()
