from fastapi.testclient import TestClient
from answerpatch import api


def test_v3_request_schemas_reject_unexpected_fields():
    client = TestClient(api.app)
    login = client.post("/v3/auth/login", json={
        "email": "someone@example.test",
        "password": "not-a-valid-password",
        "is_admin": True,
    })
    assert login.status_code == 422
    bootstrap = client.post("/v3/bootstrap", json={
        "email": "someone@example.test",
        "password": "a-long-password-123",
        "workspace_name": "Workspace",
        "is_platform_admin": True,
    })
    assert bootstrap.status_code == 422
