from fastapi.testclient import TestClient
from answerpatch import api


def test_authentication_rate_limit_is_configurable(monkeypatch):
    api._auth_attempts.clear()
    monkeypatch.setenv("ANSWERPATCH_AUTH_RATE_LIMIT", "1")
    monkeypatch.setenv("ANSWERPATCH_AUTH_RATE_WINDOW_SECONDS", "60")
    client = TestClient(api.app)
    first = client.post("/v3/auth/login", json={"email": "missing@example.test", "password": "wrong"})
    second = client.post("/v3/auth/login", json={"email": "missing@example.test", "password": "wrong"})
    assert first.status_code == 401
    assert second.status_code == 429
    assert second.headers["Retry-After"]
    api._auth_attempts.clear()
