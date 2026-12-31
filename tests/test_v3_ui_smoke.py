from pathlib import Path

from streamlit.testing.v1 import AppTest

from answerpatch import v3_client


class FakeV3Client:
    def __init__(self, base_url, token=None):
        self.token = token

    def login(self, email, password):
        self.token = "ui-smoke-token-" + email.split("@")[0]
        return {"access_token": self.token}

    def request(self, method, path, payload=None, **kwargs):
        if path == "/v3/me":
            return {"email": self.token.removeprefix("ui-smoke-token-") + "@example.test"}
        if path == "/v3/workspaces":
            role = "viewer" if self.token.endswith("viewer") else "owner"
            return [{"id": 1, "name": "Smoke workspace", "role": role}]
        if path.endswith("/documents") or path.endswith("/answers") or path.endswith("/members"):
            return []
        return {}


def _login(app, email):
    next(item for item in app.text_input if item.label == "Email address").set_value(email)
    next(item for item in app.text_input if item.label == "Password").set_value("long-enough-password")
    next(item for item in app.button if item.label == "Sign in").click().run()


def test_v3_ui_renders_unauthenticated_entry_surface():
    script = Path(__file__).resolve().parents[1] / "src" / "answerpatch" / "ui_v3.py"
    app = AppTest.from_file(str(script), default_timeout=15).run()
    assert len(app.exception) == 0
    assert app.title[0].value == "AnswerPatch V3"
    assert len(app.text_input) >= 8


def test_v3_ui_login_reaches_authenticated_workspace_surface(monkeypatch):
    monkeypatch.setattr(v3_client, "AnswerPatchV3Client", FakeV3Client)
    script = Path(__file__).resolve().parents[1] / "src" / "answerpatch" / "ui_v3.py"
    app = AppTest.from_file(str(script), default_timeout=15).run()
    _login(app, "ui-smoke@example.test")
    assert len(app.exception) == 0
    assert app.session_state["v3_token"] == "ui-smoke-token-ui-smoke"
    assert any(item.value == "Signed in as ui-smoke@example.test" for item in app.caption)


def test_v3_ui_keeps_owner_and_viewer_sessions_separate(monkeypatch):
    monkeypatch.setattr(v3_client, "AnswerPatchV3Client", FakeV3Client)
    script = Path(__file__).resolve().parents[1] / "src" / "answerpatch" / "ui_v3.py"

    owner = AppTest.from_file(str(script), default_timeout=15).run()
    _login(owner, "owner@example.test")

    viewer = AppTest.from_file(str(script), default_timeout=15).run()
    _login(viewer, "viewer@example.test")

    assert len(owner.exception) == 0
    assert len(viewer.exception) == 0
    assert owner.session_state["v3_token"] == "ui-smoke-token-owner"
    assert viewer.session_state["v3_token"] == "ui-smoke-token-viewer"
    assert len(owner.file_uploader) == 1
    assert len(viewer.file_uploader) == 0
