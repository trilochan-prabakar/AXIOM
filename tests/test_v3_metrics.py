from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import BackgroundJob, Base, User, Workspace


def test_prometheus_metrics_are_disabled_by_default(monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_V3_ONLY", "true")
    monkeypatch.setenv("ANSWERPATCH_METRICS_ENABLED", "false")
    response = TestClient(api.app).get("/metrics")
    assert response.status_code == 404


def test_prometheus_metrics_expose_low_cardinality_request_and_job_data(tmp_path, monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_V3_ONLY", "true")
    monkeypatch.setenv("ANSWERPATCH_METRICS_ENABLED", "true")
    engine = make_engine(f"sqlite:///{tmp_path / 'metrics.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    with factory.begin() as db:
        user = User(email="metrics@example.test", password_hash="test-hash")
        workspace = Workspace(name="Metrics", slug="metrics")
        db.add_all([user, workspace])
        db.flush()
        for status in ("queued", "running", "completed", "failed"):
            db.add(BackgroundJob(
                workspace_id=workspace.id,
                actor_user_id=user.id,
                job_type="revalidate",
                status=status,
                idempotency_key=f"metrics-{status}",
                payload={},
            ))

    def override_session():
        with factory() as session:
            try:
                yield session
                session.commit()
            except BaseException:
                session.rollback()
                raise

    api.app.dependency_overrides[api.get_v3_session] = override_session
    client = TestClient(api.app)
    try:
        observed = client.get("/live")
        assert observed.status_code == 200
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "answerpatch_http_requests_total" in response.text
        assert 'method="GET"' in response.text
        assert 'route="/live"' in response.text
        assert "answerpatch_http_request_duration_seconds" in response.text
        for status in ("queued", "running", "completed", "failed"):
            assert f'answerpatch_background_jobs{{status="{status}"}} 1.0' in response.text
        assert "client_ip" not in response.text
        assert "request_id" not in response.text
        assert "workspace_id" not in response.text
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
