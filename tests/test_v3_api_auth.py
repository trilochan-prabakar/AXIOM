from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base


def test_v3_bootstrap_login_session_and_workspace_isolation(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-api.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    def override_session():
        with factory() as session:
            try:
                yield session
                session.commit()
            except BaseException:
                session.rollback()
                raise

    monkeypatch.setattr(api, "v3_session_factory", factory)
    monkeypatch.setenv("ANSWERPATCH_BOOTSTRAP_TOKEN", "test-bootstrap-secret-that-is-long-enough")
    api.app.dependency_overrides[api.get_v3_session] = override_session
    client = TestClient(api.app)
    try:
        assert client.get("/v3/me").status_code == 401
        assert client.post("/v3/bootstrap", json={"email": "blocked@example.test", "password": "a-very-long-test-password", "workspace_name": "Blocked"}).status_code == 403
        created = client.post("/v3/bootstrap", headers={"X-Bootstrap-Token": "test-bootstrap-secret-that-is-long-enough"}, json={
            "email": "owner@example.test",
            "password": "a-very-long-test-password",
            "workspace_name": "Primary Workspace",
        })
        assert created.status_code == 201, created.text
        owner = created.json()
        owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
        assert client.post("/v3/bootstrap", json={
            "email": "other@example.test", "password": "another-long-password",
            "workspace_name": "Other",
        }, headers={"X-Bootstrap-Token": "test-bootstrap-secret-that-is-long-enough"}).status_code == 409
        assert client.get("/v3/me", headers=owner_headers).json()["email"] == "owner@example.test"
        assert len(client.get("/v3/workspaces", headers=owner_headers).json()) == 1

        second = client.post("/v3/workspaces", headers=owner_headers, json={"name": "Private Workspace"})
        assert second.status_code == 201
        assert len(client.get("/v3/workspaces", headers=owner_headers).json()) == 2

        login = client.post("/v3/auth/login", json={
            "email": "OWNER@example.test", "password": "a-very-long-test-password"
        })
        assert login.status_code == 200
        login_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.get("/v3/workspaces", headers=login_headers).status_code == 200
        assert client.post("/v3/auth/logout", headers=login_headers).status_code == 200
        assert client.get("/v3/me", headers=login_headers).status_code == 401
        active_login = client.post("/v3/auth/login", json={
            "email": "owner@example.test", "password": "a-very-long-test-password",
        })
        active_headers = {"Authorization": "Bearer " + active_login.json()["access_token"]}
        changed = client.post("/v3/auth/change-password", headers=active_headers, json={
            "current_password": "a-very-long-test-password",
            "new_password": "a-different-long-password",
        })
        assert changed.status_code == 200
        assert changed.json()["reauthentication_required"] is True
        assert client.get("/v3/me", headers=active_headers).status_code == 401
        assert client.post("/v3/auth/login", json={
            "email": "owner@example.test", "password": "a-different-long-password",
        }).status_code == 200

        # A separate user cannot enumerate or read another user's workspace.
        with factory() as db:
            from answerpatch.auth import create_user, create_session
            from answerpatch.models import User
            outsider = create_user(db, "outsider@example.test", "outsider-long-password")
            token, _ = create_session(db, outsider)
            db.commit()
        outsider_headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/v3/workspaces", headers=outsider_headers).json() == []
        assert client.get(f"/v3/workspaces/{owner['workspace']['id']}", headers=outsider_headers).status_code == 404
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()


def test_v3_login_rejects_invalid_credentials(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-login.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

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
    try:
        response = client.post("/v3/auth/login", json={"email": "missing@example.test", "password": "incorrect"})
        assert response.status_code == 401
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
