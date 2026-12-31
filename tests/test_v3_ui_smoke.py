from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_v3_ui_renders_unauthenticated_entry_surface():
    script = Path(__file__).resolve().parents[1] / "src" / "answerpatch" / "ui_v3.py"
    app = AppTest.from_file(str(script), default_timeout=15).run()
    assert len(app.exception) == 0
    assert app.title[0].value == "AnswerPatch V3"
    assert len(app.text_input) >= 8
