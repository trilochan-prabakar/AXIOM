import json
from unittest.mock import patch

from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base


def test_request_id_is_returned_and_logged_as_structured_event(caplog):
    client = TestClient(api.app)
    logger = __import__("logging").getLogger("answerpatch.request")
    with patch.object(logger, "info") as info:
        response = client.get("/live", headers={"X-Request-ID": "trace-2026.12.31"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-2026.12.31"
    info.assert_called_once()
    event = json.loads(info.call_args.args[0])
    assert event["event"] == "http_request"
    assert event["request_id"] == "trace-2026.12.31"
    assert event["method"] == "GET"
    assert event["path"] == "/live"
    assert event["status_code"] == 200
    assert event["duration_ms"] >= 0


def test_invalid_request_id_is_replaced():
    response = TestClient(api.app).get("/live", headers={"X-Request-ID": "bad id"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "bad id"
    assert len(response.headers["X-Request-ID"]) == 32


def test_readiness_checks_database_and_liveness_does_not(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'readiness.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    def override_session():
        with factory() as session:
            yield session

    monkeypatch.setattr(api, "v3_session_factory", factory)
    api.app.dependency_overrides[api.get_v3_session] = override_session
    client = TestClient(api.app)
    try:
        assert client.get("/live").json()["status"] == "ok"
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["database"] == "reachable"
        assert client.get("/v3/health").status_code == 200
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()
