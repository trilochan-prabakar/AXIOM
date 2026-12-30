from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.auth import create_session, create_user
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Workspace, WorkspaceMembership


def test_workspace_owner_can_manage_members_without_removing_last_owner(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-members.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        owner = create_user(db, "workspace-owner@example.test", "owner-password-long-enough")
        owner_token, _ = create_session(db, owner)
        member = create_user(db, "workspace-member@example.test", "member-password-long-enough")
        workspace = Workspace(name="Members", slug="members-v3")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=owner.id, role="owner"))
        workspace_id, member_id, owner_id = workspace.id, member.id, owner.id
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
    headers = {"Authorization": f"Bearer {owner_token}"}
    try:
        added = client.post(
            f"/v3/workspaces/{workspace_id}/members",
            headers=headers,
            json={"email": "workspace-member@example.test", "role": "member"},
        )
        assert added.status_code == 201, added.text
        assert added.json()["user_id"] == member_id
        assert client.get(f"/v3/workspaces/{workspace_id}/members", headers=headers).status_code == 200

        # A second owner may be added, but the final owner cannot be demoted or removed.
        second_owner = client.post(
            f"/v3/workspaces/{workspace_id}/members",
            headers=headers,
            json={"email": "workspace-member@example.test", "role": "owner"},
        )
        assert second_owner.status_code == 409  # existing member is not silently promoted
        last_owner = client.delete(
            f"/v3/workspaces/{workspace_id}/members/{owner_id}",
            headers=headers,
        )
        assert last_owner.status_code == 409
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
