from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.auth import create_session, create_user
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Workspace, WorkspaceMembership


def test_optional_llm_generation_requires_verifiable_evidence_citations(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-llm.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        user = create_user(db, "llm-owner@example.test", "llm-owner-password-long")
        token, _ = create_session(db, user)
        workspace = Workspace(name="LLM", slug="llm-v3")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        workspace_id = workspace.id
        db.commit()

    def override_session():
        with factory() as db:
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    monkeypatch.setattr(api, "v3_session_factory", factory)
    monkeypatch.setattr(api, "llm_configured", lambda: True)
    api.app.dependency_overrides[api.get_v3_session] = override_session
    client = TestClient(api.app)
    headers = {"Authorization": "Bearer " + token}
    try:
        source = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers=headers,
            json={"name": "retention.md", "content": "Retention is 30 days."},
        )
        assert source.status_code == 201

        monkeypatch.setattr(api, "generate_grounded_answer", lambda question, evidence: "Retention is 30 days [E1].")
        supported = client.post(
            f"/v3/workspaces/{workspace_id}/answers",
            headers=headers,
            json={"question": "What is the retention period?"},
        )
        assert supported.status_code == 201, supported.text
        assert supported.json()["generation_mode"] == "llm"
        assert supported.json()["claims"][0]["status"] == "SUPPORTED"

        monkeypatch.setattr(api, "generate_grounded_answer", lambda question, evidence: "Retention is 90 days [E1].")
        unsupported = client.post(
            f"/v3/workspaces/{workspace_id}/answers",
            headers=headers,
            json={"question": "What is the retention period?"},
        )
        assert unsupported.status_code == 201, unsupported.text
        assert unsupported.json()["claims"][0]["status"] == "UNRESOLVED"

        monkeypatch.setattr(api, "generate_grounded_answer", lambda question, evidence: (_ for _ in ()).throw(api.GenerationError("provider unavailable")))
        failed = client.post(
            f"/v3/workspaces/{workspace_id}/answers",
            headers=headers,
            json={"question": "What is the retention period?"},
        )
        assert failed.status_code == 502
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
