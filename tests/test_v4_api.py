from fastapi.testclient import TestClient

from axiom import api
from axiom.auth import create_session, create_user
from axiom.database import make_engine, make_session_factory
from axiom.models import Answer, AnswerVersion, Base, Workspace, WorkspaceMembership


def test_v4_reconciliation_api_is_workspace_scoped_and_persistent(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v4-api.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        user = create_user(db, "v4-owner@example.test", "long-test-password-123")
        token, _ = create_session(db, user)
        workspace = Workspace(name="V4 workspace", slug="v4-workspace")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        answer = Answer(workspace_id=workspace.id, question="How many users?")
        db.add(answer)
        db.flush()
        first = AnswerVersion(
            answer_id=answer.id, version_number=1,
            answer_text="The service supports 12 users.",
        )
        second = AnswerVersion(
            answer_id=answer.id, version_number=2,
            answer_text="The service supports 20 users.",
        )
        db.add_all([first, second])
        db.flush()
        answer_id, workspace_id, first_id, second_id = answer.id, workspace.id, first.id, second.id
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
        response = client.post(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/v4/reconcile",
            headers=headers,
            json={
                "previous_answer_version_id": first_id,
                "current_answer_version_id": second_id,
            },
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["result"]["transitions"][0]["relation"] == "FACTUAL_MODIFICATION"
        assert body["idempotent_replay"] is False

        replay = client.post(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/v4/reconcile",
            headers=headers,
            json={
                "previous_answer_version_id": first_id,
                "current_answer_version_id": second_id,
            },
        )
        assert replay.status_code == 200
        assert replay.json()["idempotent_replay"] is True

        run = client.get(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/v4/runs/{body['run_id']}",
            headers=headers,
        )
        assert run.status_code == 200
        assert run.json()["algorithm_version"] == body["result"]["algorithm"]

        invalid = client.post(
            f"/v3/workspaces/{workspace_id}/answers/{answer_id}/v4/reconcile",
            headers=headers,
            json={
                "previous_answer_version_id": second_id,
                "current_answer_version_id": first_id,
            },
        )
        assert invalid.status_code == 422
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
