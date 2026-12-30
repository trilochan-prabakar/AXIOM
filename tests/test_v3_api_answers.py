from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.auth import create_session, create_user
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Workspace, WorkspaceMembership


def test_v3_answer_generation_and_revalidation_job_lifecycle(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-answer.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        user = create_user(db, "answer-owner@example.test", "long-test-password-123")
        token, _ = create_session(db, user)
        workspace = Workspace(name="Answers", slug="answers-v3")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        db.commit()
        workspace_id = workspace.id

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
        doc = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers=headers,
            json={"name": "retention.md", "content": "Retention is 30 days. Backups run nightly."},
        )
        assert doc.status_code == 201, doc.text
        response = client.post(
            f"/v3/workspaces/{workspace_id}/answers",
            headers=headers,
            json={"question": "How long is retention?", "limit": 5},
        )
        assert response.status_code == 201, response.text
        answer = response.json()
        assert answer["status"] == "ANSWERED_EXTRACTIVELY"
        assert "Retention is 30 days." in answer["answer"]
        answer_id = answer["answer_id"]
        detail = client.get(f"/v3/workspaces/{workspace_id}/answers/{answer_id}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["version"] == 1
        assert len(detail.json()["claims"]) == 2
        claim_evidence = client.get(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/claims/0/evidence",
            headers=headers,
        )
        assert claim_evidence.status_code == 200
        assert claim_evidence.json()[0]["document_name"] == "retention.md"

        revised = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers=headers,
            json={"name": "retention.md", "content": "Retention is 45 days. Backups run nightly."},
        )
        assert revised.status_code == 201
        queued = client.post(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/revalidate",
            headers=headers,
            json={"idempotency_key": "answer-revalidation-1"},
        )
        assert queued.status_code == 202, queued.text
        job_id = queued.json()["job_id"]
        duplicate = client.post(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/revalidate",
            headers=headers,
            json={"idempotency_key": "answer-revalidation-1"},
        )
        assert duplicate.status_code == 202
        assert duplicate.json()["job_id"] == job_id
        from answerpatch.worker import process_one
        with factory() as db:
            outcome = process_one(db)
            db.commit()
        assert outcome["status"] == "completed"
        status = client.get(f"/v3/workspaces/{workspace_id}/jobs/{job_id}", headers=headers)
        assert status.status_code == 200
        assert status.json()["status"] == "completed"
        after = client.get(f"/v3/workspaces/{workspace_id}/answers/{answer_id}", headers=headers)
        assert after.json()["version"] == 2
        assert [claim["status"] for claim in after.json()["claims"]] == ["UNRESOLVED", "SUPPORTED"]
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
