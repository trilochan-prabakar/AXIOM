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

def test_maintenance_is_idempotent_for_same_source_state(tmp_path):
    app = AnswerPatch(tmp_path / "idempotent.db")
    app.add_source("policy", "Support is open Monday to Friday.")
    answer_id = app.create_answer("Hours?", "Support is open Monday to Friday.", "policy")
    app.revise_source("policy", "Support is open Monday to Saturday.")
    first = app.maintain(answer_id)
    second = app.maintain(answer_id)
    assert first["event_recorded"] is True
    assert second["event_recorded"] is False
    assert len([e for e in app.events(answer_id) if e["event_type"] == "REVALIDATION_COMPLETED"]) == 1


def test_source_history_is_reconstructable(tmp_path):
    app = AnswerPatch(tmp_path / "history.db")
    app.add_source("policy", "Version one.")
    app.revise_source("policy", "Version two.")
    history = app.source_versions("policy")
    assert [item["version_number"] for item in history] == [1, 2]
    assert history[0]["content"] == "Version one."

def test_user_approved_repair_changes_only_selected_claim_and_preserves_history(tmp_path):
    app = AnswerPatch(tmp_path / "repair.db")
    app.add_source("policy", "Support is open Monday to Friday. Replies take two days.")
    answer_id = app.create_answer(
        "What are the support details?",
        "Support is open Monday to Friday. Replies take two days.",
        "policy",
    )
    original = app.show_answer(answer_id)["answer"]
    app.revise_source("policy", "Support is open Monday to Saturday. Replies take two days.")
    app.maintain(answer_id)
    result = app.approve_repair(
        answer_id, 0, "Support is open Monday to Saturday.", "policy"
    )
    assert result["status"] == "REPAIR_COMMITTED"
    assert result["answer"] == "Support is open Monday to Saturday. Replies take two days."
    assert app.answer_versions(answer_id)[0]["answer_text"] == original
    current = app.show_answer(answer_id)
    assert current["claims"][0]["status"] == "REPAIRED"
    assert current["claims"][1]["claim_text"] == "Replies take two days."


def test_repair_rejects_text_not_present_in_latest_source(tmp_path):
    app = AnswerPatch(tmp_path / "repair-reject.db")
    app.add_source("policy", "Support is open Monday to Friday.")
    answer_id = app.create_answer("Hours?", "Support is open Monday to Friday.", "policy")
    app.revise_source("policy", "Support is open Monday to Saturday.")
    app.maintain(answer_id)
    with pytest.raises(ValueError, match="exactly match"):
        app.approve_repair(answer_id, 0, "Support is open every day.", "policy")
    assert app.show_answer(answer_id)["version"] == 1

def test_repair_requires_a_current_unresolved_maintenance_decision(tmp_path):
    app = AnswerPatch(tmp_path / "repair-gate.db")
    app.add_source("policy", "Support is open Monday to Friday.")
    answer_id = app.create_answer("Hours?", "Support is open Monday to Friday.", "policy")
    app.revise_source("policy", "Support is open Tuesday to Friday.")
    with pytest.raises(ValueError, match="Run maintenance"):
        app.approve_repair(answer_id, 0, "Support is open Tuesday to Friday.", "policy")
    app.maintain(answer_id)
    result = app.approve_repair(answer_id, 0, "Support is open Tuesday to Friday.", "policy")
    assert result["status"] == "REPAIR_COMMITTED"

def test_answer_citation_maps_to_the_retrieved_evidence_snapshot(tmp_path):
    import sqlite3

    app = AnswerPatch(tmp_path / "citation.db")
    app.add_source("handbook", "The emergency phone number is 112. The library closes at 6 PM.")
    retrieved = app.retrieve("emergency phone number", "handbook", limit=2)
    assert retrieved[0]["content"] == "The emergency phone number is 112."
    answer_id = app.create_answer(
        "What time does the library close?",
        "The library closes at 6 PM. [E1]",
        "handbook",
        retrieved_evidence=retrieved,
    )
    with sqlite3.connect(app.db_path) as db:
        row = db.execute(
            "SELECT es.captured_text FROM evidence_snapshots es "
            "JOIN claim_occurrences co ON co.id=es.occurrence_id "
            "JOIN answer_versions av ON av.id=co.answer_version_id "
            "WHERE av.answer_id=?",
            (answer_id,),
        ).fetchone()
    assert row[0] == retrieved[0]["content"]
