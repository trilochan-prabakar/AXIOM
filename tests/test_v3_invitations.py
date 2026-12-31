from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.auth import create_session, create_user
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Workspace, WorkspaceMembership


def test_invitation_acceptance_is_one_time_and_creates_membership(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'invite.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        owner = create_user(db, "owner-invite@example.test", "x" * 24)
        token, _ = create_session(db, owner)
        workspace = Workspace(name="Invite", slug="invite-workspace")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=owner.id, role="owner"))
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
    api.app.dependency_overrides[api.get_v3_session] = override_session
    client = TestClient(api.app)
    try:
        invited = client.post(
            f"/v3/workspaces/{workspace_id}/invitations",
            headers={"Authorization": "Bearer " + token},
            json={"email": "joiner@example.test", "role": "member"},
        )
        assert invited.status_code == 201, invited.text
        secret = invited.json()["invitation_token"]
        accepted = client.post("/v3/auth/accept-invitation", json={
            "email": "joiner@example.test",
            "invitation_token": secret,
            "password": "y" * 24,
        })
        assert accepted.status_code == 201, accepted.text
        member_token = accepted.json()["access_token"]
        workspaces = client.get(
            "/v3/workspaces",
            headers={"Authorization": "Bearer " + member_token},
        )
        assert len(workspaces.json()) == 1
        replay = client.post("/v3/auth/accept-invitation", json={
            "email": "joiner@example.test",
            "invitation_token": secret,
            "password": "y" * 24,
        })
        assert replay.status_code == 400
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
