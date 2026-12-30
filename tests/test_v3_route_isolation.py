from fastapi.testclient import TestClient
from answerpatch import api


def test_v3_only_mode_hides_legacy_unauthenticated_routes(monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_V3_ONLY", "true")
    client = TestClient(api.app)
    assert client.get("/health").status_code == 200
    assert client.get("/v3/health").status_code in (200, 503)
    assert client.get("/sources").status_code == 404
    assert client.post("/ask", json={"question": "What is this?", "source": "x"}).status_code == 404
    assert client.get("/docs").status_code == 404


def test_legacy_routes_remain_available_in_compatibility_mode(monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_V3_ONLY", "false")
    client = TestClient(api.app)
    assert client.get("/sources").status_code == 200
