from answerpatch.engine import AnswerPatch


def test_end_to_end_extractive_rag_answer_is_persisted_with_evidence(tmp_path):
    app = AnswerPatch(tmp_path / "rag.db")
    app.add_source("handbook", "Support is available Monday to Friday. Replies arrive within two business days.")
    result = app.answer_question("When is support available?", "handbook")
    assert result["status"] == "ANSWERED_EXTRACTIVELY"
    assert result["answer_id"] is not None
    assert "Monday to Friday" in result["answer"]
    assert result["evidence"]
    stored = app.show_answer(result["answer_id"])
    assert stored["answer"] == result["answer"]


def test_question_without_matching_evidence_abstains(tmp_path):
    app = AnswerPatch(tmp_path / "rag.db")
    app.add_source("handbook", "Support is available Monday to Friday.")
    result = app.answer_question("Explain quantum entanglement", "handbook")
    assert result["status"] == "NO_RELEVANT_EVIDENCE"
    assert result["answer"] is None

def test_answer_history_retains_original_version(tmp_path):
    app = AnswerPatch(tmp_path / "answer-history.db")
    app.add_source("handbook", "Support is open Monday to Friday.")
    result = app.answer_question("When is support available?", "handbook")
    history = app.answer_versions(result["answer_id"])
    assert len(history) == 1
    assert history[0]["answer_text"] == result["answer"]
