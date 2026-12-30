import json
import urllib.error
from io import BytesIO
from unittest.mock import patch

import pytest

from answerpatch.v3_client import APIError, AnswerPatchV3Client


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_client_sends_bearer_token_and_json_payload():
    client = AnswerPatchV3Client("http://localhost:8000/", token="secret")
    with patch("urllib.request.urlopen", return_value=FakeResponse(b'{"ok":true}')) as mocked:
        assert client.request("POST", "/v3/workspaces", {"name": "Research"}) == {"ok": True}
    request = mocked.call_args.args[0]
    assert request.full_url == "http://localhost:8000/v3/workspaces"
    assert request.get_header("Authorization") == "Bearer secret"
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == {"name": "Research"}


def test_client_builds_multipart_upload_without_losing_bytes():
    client = AnswerPatchV3Client("http://localhost:8000", token="token")
    content = b"document body\x00\xff"
    with patch("urllib.request.urlopen", return_value=FakeResponse(b'{"stored":true}')) as mocked:
        result = client.request(
            "POST", "/upload", file_name='../unsafe"name.txt', file_bytes=content
        )
    request = mocked.call_args.args[0]
    assert result == {"stored": True}
    assert request.get_header("Authorization") == "Bearer token"
    assert "multipart/form-data; boundary=" in request.get_header("Content-type")
    assert b'filename=".._unsafe_name.txt"' in request.data
    assert content in request.data


def test_client_converts_http_error_detail():
    client = AnswerPatchV3Client("http://localhost:8000")
    error = urllib.error.HTTPError(
        "http://localhost:8000/login", 401, "Unauthorized", {},
        BytesIO(b'{"detail":"Invalid credentials"}'),
    )
    with patch("urllib.request.urlopen", side_effect=error):
        with pytest.raises(APIError, match="Invalid credentials") as caught:
            client.request("POST", "/login", {"email": "a"})
    assert caught.value.status_code == 401


def test_client_rejects_non_http_api_url():
    with pytest.raises(APIError, match="http:// or https://"):
        AnswerPatchV3Client("file:///tmp/api").request("GET", "/health")


def test_bootstrap_never_sends_bearer_token():
    client = AnswerPatchV3Client("http://localhost:8000", token="existing-session")
    with patch("urllib.request.urlopen", return_value=FakeResponse(b'{"access_token":"new"}')) as mocked:
        client.bootstrap("owner@example.test", "long-password-value", "Workspace", "operator-secret")
    request = mocked.call_args.args[0]
    assert request.get_header("Authorization") is None
    assert request.get_header("X-bootstrap-token") == "operator-secret"


def test_accept_invitation_stores_returned_session_token():
    client = AnswerPatchV3Client("http://localhost:8000")
    response = {
        "access_token": "invited-session",
        "workspace": {"id": 7, "name": "Research", "role": "editor"},
    }
    with patch("urllib.request.urlopen", return_value=FakeResponse(json.dumps(response).encode())) as mocked:
        result = client.accept_invitation("member@example.test", "one-time-token-value", "long-password")
    assert result == response
    assert client.token == "invited-session"
    request = mocked.call_args.args[0]
    assert json.loads(request.data) == {
        "email": "member@example.test",
        "invitation_token": "one-time-token-value",
        "password": "long-password",
    }
