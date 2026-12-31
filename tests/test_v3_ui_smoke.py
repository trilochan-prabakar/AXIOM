from pathlib import Path

from streamlit.testing.v1 import AppTest

from answerpatch import v3_client


class FakeV3Client:
    def __init__(self, base_url, token=None):
        self.token = token

    def login(self, email, password):
        self.token = "ui-smoke-token"
        return {"access_token": self.token}

    def request(self, method, path, payload=None, **kwargs):
        if path == "/v3/me":
            return {"email": "ui-smoke@example.test"}
        if path == "/v3/workspaces":
            return [{"id": 1, "name": "Smoke workspace", "role": "owner"}]
        if path.endswith("/documents") or path.endswith("/answers") or path.endswith("/members"):
            return []
        return {}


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
    app.text_input[1].set_value("ui-smoke@example.test")
    app.text_input[2].set_value("long-enough-password")
    app.button[0].click().run()
    assert len(app.exception) == 0
    assert app.session_state["v3_token"] == "ui-smoke-token"
    assert any(item.value == "Signed in as ui-smoke@example.test" for item in app.caption)
