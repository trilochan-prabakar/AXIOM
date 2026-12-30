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
