from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.auth import create_session, create_user
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Workspace, WorkspaceMembership


def test_v3_documents_are_versioned_and_workspace_scoped(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-documents.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        owner = create_user(db, "owner-docs@example.test", "owner-password-long-enough")
        token, _ = create_session(db, owner)
        workspace = Workspace(name="Owner Space", slug="owner-space-test")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=owner.id, role="owner"))
        workspace_id = workspace.id
        outsider = create_user(db, "outsider-docs@example.test", "outsider-password-long-enough")
        outsider_token, _ = create_session(db, outsider)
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
    owner_headers = {"Authorization": f"Bearer {token}"}
    outsider_headers = {"Authorization": f"Bearer {outsider_token}"}
    try:
        created = client.post(f"/v3/workspaces/{workspace_id}/documents", headers=owner_headers, json={"name": "policy.md", "content": "Retention is 30 days. " * 100})
        assert created.status_code == 201, created.text
        assert created.json()["version_number"] == 1
        monkeypatch.setattr(api, "MAX_V3_DOCUMENT_CHUNKS", 1)
        excessive_chunks = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers=owner_headers,
            json={"name": "too-many-chunks.md", "content": "x" * 2500},
        )
        assert excessive_chunks.status_code == 413
        monkeypatch.setattr(api, "MAX_V3_DOCUMENT_CHUNKS", 2000)
        duplicate_content = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers=owner_headers,
            json={"name": "policy.md", "content": "Retention is 30 days. " * 100},
        )
        assert duplicate_content.status_code == 201
        assert duplicate_content.json()["version_number"] == 1
        assert duplicate_content.json()["unchanged"] is True
        assert created.json()["chunk_count"] >= 1
        updated = client.post(f"/v3/workspaces/{workspace_id}/documents", headers=owner_headers, json={"name": "policy.md", "content": "Retention is 45 days."})
        assert updated.status_code == 201, updated.text
        assert updated.json()["version_number"] == 2
        listed = client.get(f"/v3/workspaces/{workspace_id}/documents", headers=owner_headers)
        assert listed.status_code == 200
        assert listed.json() == [{"id": created.json()["document_id"], "name": "policy.md", "latest_version": 2}]
        versions = client.get(f"/v3/workspaces/{workspace_id}/documents/{created.json()['document_id']}/versions", headers=owner_headers)
        assert [item["version_number"] for item in versions.json()] == [1, 2]
        assert client.get(f"/v3/workspaces/{workspace_id}/documents", headers=outsider_headers).status_code == 404
        assert client.get(
            f"/v3/workspaces/{workspace_id}/documents/{created.json()['document_id']}/evidence",
            headers=outsider_headers,
        ).status_code == 404
        assert client.post(f"/v3/workspaces/{workspace_id}/documents", headers=outsider_headers, json={"name": "stolen.md", "content": "secret"}).status_code == 404
        assert client.post(f"/v3/workspaces/{workspace_id}/documents", json={"name": "anonymous.md", "content": "secret"}).status_code == 401
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()

def test_viewer_cannot_create_documents(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-viewer.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        viewer = create_user(db, "viewer-docs@example.test", "viewer-password-long-enough")
        token, _ = create_session(db, viewer)
        workspace = Workspace(name="Read Only", slug="read-only-v3")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=viewer.id, role="viewer"))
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
    try:
        client = TestClient(api.app)
        response = client.post(
            f"/v3/workspaces/{workspace_id}/documents",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "blocked.md", "content": "Should not be accepted."},
        )
        assert response.status_code == 404
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
