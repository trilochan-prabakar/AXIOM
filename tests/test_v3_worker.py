import pytest
from answerpatch.database import make_engine, make_session_factory, session_scope
from answerpatch.models import Base, Answer, AnswerVersion, BackgroundJob, Claim, ClaimOccurrence, Document, DocumentVersion, EvidenceChunk, EvidenceSnapshot, User, Workspace
from answerpatch.jobs import enqueue_job
from answerpatch.worker import process_one


def test_revalidation_worker_preserves_claim_when_current_source_contains_it(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'worker.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with session_scope(factory) as db:
        user = User(email="worker-v3@example.test", password_hash="test")
        workspace = Workspace(name="Worker", slug="worker-v3")
        db.add_all([user, workspace])
        db.flush()
        doc = Document(workspace_id=workspace.id, name="policy.md")
        db.add(doc)
        db.flush()
        old = DocumentVersion(document_id=doc.id, version_number=1, content_hash="a"*64, content="Retention is 30 days.")
        new = DocumentVersion(document_id=doc.id, version_number=2, content_hash="b"*64, content="Retention is 30 days. Backups run nightly.")
        db.add_all([old, new])
        db.flush()
        old_chunk = EvidenceChunk(document_version_id=old.id, chunk_index=0, content="Retention is 30 days.", content_hash="c"*64)
        new_chunk = EvidenceChunk(document_version_id=new.id, chunk_index=0, content="Retention is 30 days. Backups run nightly.", content_hash="g"*64)
        db.add_all([old_chunk, new_chunk])
        db.flush()
        answer = Answer(workspace_id=workspace.id, question="What is the retention period?")
        db.add(answer)
        db.flush()
        av = AnswerVersion(answer_id=answer.id, version_number=1, answer_text="Retention is 30 days.")
        db.add(av)
        db.flush()
        answer.current_version_id = av.id
        claim = Claim()
        db.add(claim)
        db.flush()
        occurrence = ClaimOccurrence(claim_id=claim.id, answer_version_id=av.id, claim_text="Retention is 30 days.", ordinal=0)
        db.add(occurrence)
        db.flush()
        db.add(EvidenceSnapshot(occurrence_id=occurrence.id, evidence_chunk_id=old_chunk.id, captured_text=old_chunk.content, captured_hash=old_chunk.content_hash))
        enqueue_job(db, workspace_id=workspace.id, actor_user_id=user.id, job_type="revalidate_answer", idempotency_key="worker-test", payload={"answer_id": answer.id})
        answer_id = answer.id
    with session_scope(factory) as db:
        result = process_one(db)
        assert result["status"] == "completed"
        assert result["result"]["decisions"][0]["status"] == "SUPPORTED"
    with factory() as db:
        job = db.query(BackgroundJob).filter_by(idempotency_key="worker-test").one()
        assert job.status == "completed"
        assert db.query(EvidenceSnapshot).count() == 2
        answer = db.get(Answer, answer_id)
        versions = db.query(AnswerVersion).filter_by(answer_id=answer_id).order_by(AnswerVersion.version_number).all()
        assert db.get(AnswerVersion, answer.current_version_id).version_number == 2
        assert versions[0].answer_text == versions[1].answer_text
        historical = db.query(ClaimOccurrence).filter_by(answer_version_id=versions[0].id).one()
        current = db.query(ClaimOccurrence).filter_by(answer_version_id=versions[1].id).one()
        assert historical.status == "SUPPORTED"
        assert current.status == "SUPPORTED"
    engine.dispose()


def test_revalidation_worker_marks_removed_claim_unresolved(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'worker-unresolved.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with session_scope(factory) as db:
        user = User(email="worker-unresolved@example.test", password_hash="test")
        workspace = Workspace(name="Worker", slug="worker-unresolved")
        db.add_all([user, workspace])
        db.flush()
        doc = Document(workspace_id=workspace.id, name="policy.md")
        db.add(doc)
        db.flush()
        old = DocumentVersion(document_id=doc.id, version_number=1, content_hash="d"*64, content="Retention is 30 days.")
        new = DocumentVersion(document_id=doc.id, version_number=2, content_hash="e"*64, content="Retention is 45 days.")
        db.add_all([old, new])
        db.flush()
        chunk = EvidenceChunk(document_version_id=old.id, chunk_index=0, content="Retention is 30 days.", content_hash="f"*64)
        db.add(chunk)
        db.flush()
        answer = Answer(workspace_id=workspace.id, question="Retention?")
        db.add(answer)
        db.flush()
        av = AnswerVersion(answer_id=answer.id, version_number=1, answer_text="Retention is 30 days.")
        db.add(av)
        db.flush()
        answer.current_version_id = av.id
        claim = Claim()
        db.add(claim)
        db.flush()
        occurrence = ClaimOccurrence(claim_id=claim.id, answer_version_id=av.id, claim_text="Retention is 30 days.", ordinal=0)
        db.add(occurrence)
        db.flush()
        db.add(EvidenceSnapshot(occurrence_id=occurrence.id, evidence_chunk_id=chunk.id, captured_text=chunk.content, captured_hash=chunk.content_hash))
        enqueue_job(db, workspace_id=workspace.id, actor_user_id=user.id, job_type="revalidate_answer", idempotency_key="worker-unresolved", payload={"answer_id": answer.id})
    with session_scope(factory) as db:
        result = process_one(db)
        assert result["result"]["decisions"][0]["status"] == "UNRESOLVED"
    engine.dispose()
