import pytest
from answerpatch.engine import AnswerPatch


def test_source_versions_are_immutable_and_identical_ingest_is_idempotent(tmp_path):
    app=AnswerPatch(tmp_path / "test.db")
    first=app.add_source("policy","Support is open Monday to Friday.")
    same=app.add_source("policy","Support is open Monday to Friday.")
    second=app.add_source("policy","Support is open Monday to Saturday.")
    assert first == same
    assert second != first


def test_maintenance_flags_changed_claim_and_preserves_original_answer(tmp_path):
    app=AnswerPatch(tmp_path / "test.db")
    app.add_source("policy","Support is open Monday to Friday. Replies take two days.")
    answer_id=app.create_answer("When is support open?","Support is open Monday to Friday.","policy")
    app.revise_source("policy","Support is open Monday to Saturday. Replies take two days.")
    result=app.maintain(answer_id)
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["decisions"][0]["status"] == "UNRESOLVED"
    assert app.show_answer(answer_id)["answer"] == "Support is open Monday to Friday."


def test_unchanged_evidence_revalidates_without_new_answer_version(tmp_path):
    app=AnswerPatch(tmp_path / "test.db")
    app.add_source("policy","Support is open Monday to Friday. Replies take two days.")
    answer_id=app.create_answer("Hours?","Support is open Monday to Friday.","policy")
    app.revise_source("policy","Support is open Monday to Friday. Replies take one day.")
    result=app.maintain(answer_id)
    assert result["decisions"][0]["status"] == "REVALIDATED_SUPPORTED"
    assert result["new_answer_version"] is None

def test_source_content_can_return_to_an_older_version(tmp_path):
    app = AnswerPatch(tmp_path / "cycle.db")
    first = app.add_source("policy", "Support is open Monday to Friday.")
    app.add_source("policy", "Support is open Monday to Saturday.")
    third = app.add_source("policy", "Support is open Monday to Friday.")
    assert third != first
    assert app.list_sources()[0]["version_number"] == 3


def test_historical_source_and_answer_records_are_database_immutable(tmp_path):
    import sqlite3

    app = AnswerPatch(tmp_path / "immutable.db")
    version_id = app.add_source("policy", "Support is open weekdays.")
    answer_id = app.create_answer("Hours?", "Support is open weekdays.", "policy")
    with sqlite3.connect(app.db_path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE document_versions SET content='tampered' WHERE id=?", (version_id,))
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE answer_versions SET answer_text='tampered' WHERE answer_id=?", (answer_id,))
