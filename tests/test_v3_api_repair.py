from fastapi.testclient import TestClient
from sqlalchemy import select
from answerpatch import api
from answerpatch.auth import create_session, create_user
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Answer, AnswerVersion, ClaimOccurrence, V3AuditEvent, Workspace, WorkspaceMembership


def test_v3_repair_requires_unresolved_claim_and_current_source_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_AUDIT_SIGNING_KEY", "z" * 64)
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-repair.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        user = create_user(db, "repair-owner@example.test", "repair-password-long-enough")
        token, _ = create_session(db, user)
        workspace = Workspace(name="Repair", slug="repair-v3")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        workspace_id = workspace.id
        db.commit()

    def override_session():
        with factory() as session:
            try:
                yield session
                session.commit()
            except BaseException:
                session.rollback()
                raise

    monkeypatch.setattr(api, "v3_session_factory", factory)
    api.app.dependency_overrides[api.get_v3_session] = override_session
    client = TestClient(api.app)
    headers = {"Authorization": f"Bearer {token}"}
    try:
        source = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers=headers,
            json={"name": "retention.md", "content": "Retention is 30 days."},
        )
        assert source.status_code == 201, source.text
        document_id = source.json()["document_id"]
        answer_response = client.post(
            f"/v3/workspaces/{workspace_id}/answers",
            headers=headers,
            json={"question": "What is the retention period?"},
        )
        assert answer_response.status_code == 201, answer_response.text
        answer_id = answer_response.json()["answer_id"]
        with factory() as db:
            answer = db.get(Answer, answer_id)
            current = db.get(AnswerVersion, answer.current_version_id)
            claim = db.scalar(select(ClaimOccurrence).where(ClaimOccurrence.answer_version_id == current.id))
            claim.status = "UNRESOLVED"
            db.commit()
        revision = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers=headers,
            json={"name": "retention.md", "content": "Retention is 45 days."},
        )
        assert revision.status_code == 201, revision.text
        repaired = client.post(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/repair",
            headers=headers,
            json={"claim_ordinal": 0, "document_id": document_id, "replacement_text": "Retention is 45 days."},
        )
        assert repaired.status_code == 200, repaired.text
        assert repaired.json()["status"] == "REPAIR_COMMITTED"
        assert "Retention is 45 days." in repaired.json()["answer"]
        history = client.get(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/versions",
            headers=headers,
        )
        assert history.status_code == 200
        assert [item["version_number"] for item in history.json()] == [1, 2]
        assert history.json()[0]["answer_text"] == "Retention is 30 days."
        events = client.get(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/events",
            headers=headers,
        )
        assert events.status_code == 200
        assert any(item["event_type"] == "V3_CLAIM_REPAIR_APPROVED" for item in events.json())
        audit_events = client.get(
            f"/v3/workspaces/{workspace_id}/audit/events",
            headers=headers,
        )
        assert audit_events.status_code == 200
        assert [item["sequence"] for item in audit_events.json()] == list(range(1, len(audit_events.json()) + 1))
        verified = client.get(f"/v3/workspaces/{workspace_id}/audit/verify", headers=headers)
        assert verified.json()["valid"] is True
        assert verified.json()["checked"] >= 3
        checkpoint = client.post(
            f"/v3/workspaces/{workspace_id}/audit/checkpoints",
            headers=headers,
            json={"external_reference": "offline-witness:ci-test"},
        )
        assert checkpoint.status_code == 201, checkpoint.text
        checkpoint_check = client.get(
            f"/v3/workspaces/{workspace_id}/audit/checkpoints/verify",
            headers=headers,
        )
        assert checkpoint_check.json()["valid"] is True
        with factory() as db:
            first_event = db.scalar(
                select(V3AuditEvent).where(V3AuditEvent.workspace_id == workspace_id)
                .order_by(V3AuditEvent.sequence).limit(1)
            )
            first_event.payload = {**first_event.payload, "tampered": True}
            db.commit()
        tampered = client.get(f"/v3/workspaces/{workspace_id}/audit/verify", headers=headers)
        assert tampered.status_code == 200
        assert tampered.json()["valid"] is False
        assert tampered.json()["reason"] == "payload_hash_mismatch"
        checkpoint_tampered = client.get(
            f"/v3/workspaces/{workspace_id}/audit/checkpoints/verify",
            headers=headers,
        )
        assert checkpoint_tampered.json()["valid"] is False
        with factory() as db:
            answer = db.get(Answer, answer_id)
            versions = db.scalars(select(AnswerVersion).where(AnswerVersion.answer_id == answer_id).order_by(AnswerVersion.version_number)).all()
            assert len(versions) == 2
            assert versions[0].answer_text == "Retention is 30 days."
            assert versions[1].answer_text == "Retention is 45 days."
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
