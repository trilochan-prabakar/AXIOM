"""Small standard-library HTTP client for the authenticated V3 API."""
from __future__ import annotations

import json
import secrets
import urllib.error
import urllib.request
from typing import Any


class APIError(RuntimeError):
    """An HTTP or transport error returned while calling the V3 API."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class AnswerPatchV3Client:
    """Authenticated API client; it never persists credentials outside its caller."""

    def __init__(self, base_url: str, token: str | None = None, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        file_name: str | None = None,
        file_bytes: bytes | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        if not self.base_url.startswith(("http://", "https://")):
            raise APIError("API URL must use http:// or https://")
        headers = {"Accept": "application/json"}
        body = None
        if file_name is not None:
            if file_bytes is None:
                raise APIError("File bytes are required for an upload")
            boundary = "AnswerPatch-" + secrets.token_hex(16)
            safe_name = file_name.replace("\\", "_").replace("/", "_").replace('"', "_").replace("\r", "_").replace("\n", "_")
            body = (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("ascii")
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        elif payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if extra_headers:
            headers.update(extra_headers)
        request = urllib.request.Request(
            self.base_url + "/" + path.lstrip("/"),
            data=body,
            headers=headers,
            method=method.upper(),
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                detail = json.loads(raw.decode("utf-8")).get("detail", raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                detail = "The API returned an HTTP error"
            raise APIError(str(detail), exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise APIError(f"Could not reach the AnswerPatch API: {exc}") from exc
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise APIError("The API returned an invalid JSON response") from exc

    def login(self, email: str, password: str) -> dict[str, Any]:
        result = self.request("POST", "/v3/auth/login", {"email": email, "password": password})
        self.token = result["access_token"]
        return result

    def bootstrap(self, email: str, password: str, workspace_name: str, bootstrap_token: str) -> dict[str, Any]:
        # Bootstrap is the only call that uses a one-time operator header.
        original = self.token
        self.token = None
        try:
            result = self.request(
                "POST", "/v3/bootstrap",
                {"email": email, "password": password, "workspace_name": workspace_name},
                extra_headers={"X-Bootstrap-Token": bootstrap_token},
            )
        finally:
            self.token = original
        return result

    def accept_invitation(self, email: str, invitation_token: str, password: str) -> dict[str, Any]:
        result = self.request(
            "POST", "/v3/auth/accept-invitation",
            {"email": email, "invitation_token": invitation_token, "password": password},
        )
        self.token = result["access_token"]
        return result

    def upload(self, workspace_id: int, file_name: str, file_bytes: bytes) -> Any:
        return self.request(
            "POST", f"/v3/workspaces/{workspace_id}/documents/upload",
            file_name=file_name, file_bytes=file_bytes,
        )
