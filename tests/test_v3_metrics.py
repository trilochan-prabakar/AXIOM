from fastapi.testclient import TestClient
from answerpatch import api


def test_prometheus_metrics_are_disabled_by_default(monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_V3_ONLY", "true")
    monkeypatch.setenv("ANSWERPATCH_METRICS_ENABLED", "false")
    response = TestClient(api.app).get("/metrics")
    assert response.status_code == 404


def test_prometheus_metrics_expose_low_cardinality_request_data(monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_V3_ONLY", "true")
    monkeypatch.setenv("ANSWERPATCH_METRICS_ENABLED", "true")
    client = TestClient(api.app)
    observed = client.get("/live")
    assert observed.status_code == 200
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "answerpatch_http_requests_total" in response.text
    assert 'method="GET"' in response.text
    assert 'route="/live"' in response.text
    assert "answerpatch_http_request_duration_seconds" in response.text
    assert "client_ip" not in response.text
    assert "request_id" not in response.text
