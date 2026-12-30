from answerpatch.engine import AnswerPatch
from answerpatch.v2 import AnswerPatchV2
from answerpatch.claims import extract_atomic_claims, infer_lineage
from answerpatch.nli import NLIValidator, TemperatureCalibrator, expected_calibration_error, fit_temperature, fit_calibration_file
import sqlite3
import json
import pytest


def _app(tmp_path):
    base = AnswerPatch(tmp_path / "v2.db")
    v2 = AnswerPatchV2(tmp_path / "v2.db")
    return base, v2


def test_atomic_claim_extraction_splits_independent_clauses():
    claims = extract_atomic_claims("The service is available. The portal is offline and users can call support.")
    assert [c.text for c in claims] == [
        "The service is available.",
        "The portal is offline",
        "users can call support.",
    ]
    source = "The service is available. The portal is offline and users can call support."
    assert all(source[item.start_offset:item.end_offset] == item.text for item in claims)


def test_claim_lineage_detects_rephrasing_and_split():
    result = infer_lineage(
        ["Support is open Monday to Friday."],
        ["Support operates from Monday through Friday.", "Support is closed on weekends."],
        threshold=0.25,
    )
    assert result[0]["relation"] == "SPLIT_FROM"


def test_register_claims_is_idempotent(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open weekdays.")
    answer_id = base.create_answer("Hours?", "Support is open weekdays.", "policy")
    first = v2.register_answer_claims(answer_id)
    second = v2.register_answer_claims(answer_id)
    assert first["claims"] == second["claims"]
    assert second["already_registered"] is True


def test_alternative_group_uses_or_semantics(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open weekdays.")
    base.add_source("faq", "Support is available by phone.")
    answer_id = base.create_answer("Hours?", "Support is open weekdays.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
    group = v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [
        {"evidence_chunk_id": ids[0]}, {"evidence_chunk_id": ids[1]}
    ])
    assert group > 0
    v2.validator.model_name = "test-model"
    calls = {"n": 0}
    def alternative_pipeline(**kwargs):
        calls["n"] += 1
        scores = [0.02, 0.02, 0.96] if calls["n"] == 1 else [0.91, 0.02, 0.07]
        return {"labels": ["entailment", "contradiction", "neutral"], "scores": scores}
    v2.validator._pipeline = alternative_pipeline
    result = v2.validate_claim(answer_id, 0)
    assert result["status"] == "SUPPORTED"
    assert result["groups"][0]["supported"] is True


def test_joint_group_requires_all_supporting_members(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "The office opens at 9 AM. The office closes at 5 PM.")
    answer_id = base.create_answer("Hours?", "The office opens at 9 AM and the office closes at 5 PM.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
    v2.add_evidence_group(answer_id, 0, "JOINT", [
        {"evidence_chunk_id": ids[0]}, {"evidence_chunk_id": ids[1]}
    ])
    calls = {"n": 0}
    def fake_pipeline(**kwargs):
        calls["n"] += 1
        scores = [0.92, 0.02, 0.06] if calls["n"] == 1 else [0.1, 0.1, 0.8]
        return {"labels": ["entailment", "contradiction", "neutral"], "scores": scores}
    v2.validator.model_name = "test-model"
    v2.validator._pipeline = fake_pipeline
    result = v2.validate_claim(answer_id, 0)
    assert result["status"] == "UNRESOLVED"
    assert result["groups"][0]["supported"] is False


def test_selective_revalidation_only_rechecks_stale_dependencies(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open Monday to Friday. Replies take two days.")
    answer_id = base.create_answer(
        "Support details?", "Support is open Monday to Friday. Replies take two days.", "policy"
    )
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
    v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [{"evidence_chunk_id": ids[0]}])
    v2.add_evidence_group(answer_id, 1, "ALTERNATIVE", [{"evidence_chunk_id": ids[1]}])
    base.revise_source("policy", "Support is open Tuesday to Friday. Replies take two days.")
    v2.validator.model_name = "test-model"
    v2.validator._pipeline = lambda **kwargs: {
        "labels": ["entailment", "contradiction", "neutral"], "scores": [0.91, 0.02, 0.07]
    }
    result = v2.revalidate_answer(answer_id)
    assert result["total_claims"] == 2
    assert result["revalidated_claims"] == 1
    assert result["full_regeneration_claims"] == 2
    assert result["preserved_without_revalidation"] == 1


def test_selective_revalidation_preserves_claim_with_surviving_evidence(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open Monday to Friday. Replies take two days.")
    answer_id = base.create_answer(
        "Support details?", "Support is open Monday to Friday. Replies take two days.", "policy"
    )
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
    v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [{"evidence_chunk_id": ids[0]}])
    v2.add_evidence_group(answer_id, 1, "ALTERNATIVE", [{"evidence_chunk_id": ids[1]}])
    base.revise_source("policy", "Support is open Tuesday to Friday. Replies take two days.")
    v2.validator.model_name = "test-model"
    v2.validator._pipeline = lambda **kwargs: {
        "labels": ["entailment", "contradiction", "neutral"], "scores": [0.91, 0.02, 0.07]
    }
    result = v2.revalidate_answer(answer_id)
    assert result["revalidated_claims"] == 1
    assert result["preserved_without_revalidation"] == 1
    assert result["avoided_revalidations"] == 1


def test_audit_chain_verifies_and_database_prevents_edits(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open weekdays.")
    answer_id = base.create_answer("Hours?", "Support is open weekdays.", "policy")
    v2.register_answer_claims(answer_id)
    assert v2.verify_audit()["valid"] is True
    with sqlite3.connect(base.db_path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE v2_audit_events SET payload='{}' WHERE sequence=1")
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE v2_claim_versions SET claim_text='tampered' WHERE id=1")
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE v2_claims SET logical_key='tampered' WHERE id=1")
        db.execute("DROP TRIGGER immutable_v2_audit_update")
        db.execute("UPDATE v2_audit_events SET payload='{}' WHERE sequence=1")
    assert v2.verify_audit()["valid"] is False


def test_temperature_calibration_and_ece():
    calibrated = TemperatureCalibrator(temperature=2.0).calibrate(
        {"entailment": 0.9, "contradiction": 0.05, "neutral": 0.05}
    )
    assert abs(sum(calibrated.values()) - 1.0) < 1e-9
    assert calibrated["entailment"] < 0.9
    assert expected_calibration_error([0.9, 0.8], [True, False], bins=2) >= 0


def test_calibrator_rejects_invalid_temperature():
    with pytest.raises(ValueError):
        TemperatureCalibrator(0)

def test_temperature_is_fitted_against_held_out_labels():
    rows = [
        {"entailment": 0.75, "contradiction": 0.15, "neutral": 0.10},
        {"entailment": 0.20, "contradiction": 0.65, "neutral": 0.15},
        {"entailment": 0.15, "contradiction": 0.20, "neutral": 0.65},
    ]
    result = fit_temperature(rows, ["entailment", "contradiction", "neutral"])
    assert result["samples"] == 3
    assert result["temperature"] > 0
    assert result["method"] == "grid_search_temperature_scaling"

def test_claim_identity_and_lineage_survive_answer_repair(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open Monday to Friday.")
    answer_id = base.create_answer("Hours?", "Support is open Monday to Friday.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        original_claim_id = db.execute(
            "SELECT cv.v2_claim_id FROM v2_claim_occurrences co "
            "JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id "
            "WHERE co.answer_version_id=(SELECT current_version_id FROM answers WHERE id=?)",
            (answer_id,),
        ).fetchone()[0]
    base.revise_source("policy", "Support is open Tuesday to Friday.")
    base.maintain(answer_id)
    base.approve_repair(answer_id, 0, "Support is open Tuesday to Friday.", "policy")
    lineage = v2.register_answer_claims(answer_id)
    assert lineage["lineage"][0]["relation"] == "SAME_FACT_REPHRASED"
    with sqlite3.connect(base.db_path) as db:
        current_claim_id = db.execute(
            "SELECT cv.v2_claim_id FROM v2_claim_occurrences co "
            "JOIN v2_claim_versions cv ON cv.id=co.v2_claim_version_id "
            "WHERE co.answer_version_id=(SELECT current_version_id FROM answers WHERE id=?)",
            (answer_id,),
        ).fetchone()[0]
    assert current_claim_id == original_claim_id

def test_semantic_claim_extraction_mode_uses_configured_provider(tmp_path, monkeypatch):
    import answerpatch.v2 as v2_module
    monkeypatch.setenv("ANSWERPATCH_CLAIM_EXTRACTION_MODE", "semantic")
    monkeypatch.setattr(v2_module, "llm_extract_atomic_claims",
                        lambda question, text: ["The office opens at 9 AM.", "The office closes at 5 PM."])
    base = AnswerPatch(tmp_path / "semantic.db")
    base.add_source("policy", "The office opens at 9 AM and closes at 5 PM.")
    answer_id = base.create_answer("What are the hours?", "The office opens at 9 AM and closes at 5 PM.", "policy")
    v2 = AnswerPatchV2(tmp_path / "semantic.db")
    registered = v2.register_answer_claims(answer_id)
    assert registered["claims"] == ["The office opens at 9 AM.", "The office closes at 5 PM."]


def test_repair_commit_rejects_superseded_evidence(tmp_path):
    base, v2 = _app(tmp_path)
    old_version = base.add_source("policy", "Support is open Monday to Friday.")
    answer_id = base.create_answer("Hours?", "Support is open Monday to Friday.", "policy")
    v2.register_answer_claims(answer_id)
    base.revise_source("policy", "Support is open Tuesday to Friday.")
    with sqlite3.connect(base.db_path) as db:
        old_chunk = db.execute(
            "SELECT id FROM evidence_chunks WHERE document_version_id=? LIMIT 1", (old_version,)
        ).fetchone()[0]
    with pytest.raises(ValueError, match="current source version"):
        v2.commit_repair(answer_id, 0, old_chunk)

def test_v2_repair_commits_one_atomic_claim_and_preserves_sibling_claim(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Portal is offline. Users can call support.")
    answer_id = base.create_answer(
        "What is the portal status and support option?",
        "Portal is offline. Users can call support.", "policy"
    )
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        old_ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
    v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [{"evidence_chunk_id": old_ids[0]}])
    v2.add_evidence_group(answer_id, 1, "ALTERNATIVE", [{"evidence_chunk_id": old_ids[1]}])
    base.revise_source("policy", "Portal is online. Users can call support.")
    new_chunks = v2.evidence_catalog()
    new_portal = next(row for row in new_chunks if row["content"] == "Portal is online.")
    calls = {"count": 0}
    def fake_pipeline(**kwargs):
        calls["count"] += 1
        scores = [0.02, 0.02, 0.96] if calls["count"] == 1 else [0.94, 0.02, 0.04]
        return {"labels": ["entailment", "contradiction", "neutral"], "scores": scores}
    v2.validator.model_name = "test-model"
    v2.validator._pipeline = fake_pipeline
    review = v2.revalidate_answer(answer_id)
    assert review["decisions"][0]["status"] == "UNRESOLVED"
    committed = v2.commit_repair(answer_id, 0, new_portal["id"])
    assert committed["status"] == "REPAIR_COMMITTED"
    assert committed["answer"] == "Portal is online. Users can call support."
    current = base.show_answer(answer_id)
    assert current["claims"][1]["claim_text"] == "Users can call support."
    assert v2.verify_audit()["valid"] is True

def test_lexical_fallback_never_claims_semantic_support(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open weekdays.")
    answer_id = base.create_answer("Hours?", "Support is open weekdays.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        chunk_id = db.execute("SELECT id FROM evidence_chunks LIMIT 1").fetchone()[0]
    v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [{"evidence_chunk_id": chunk_id}])
    result = v2.validate_claim(answer_id, 0)
    assert result["status"] == "UNRESOLVED"
    assert result["evidence_results"][0]["predicted"] == "neutral"
    assert result["evidence_results"][0]["method"] == "lexical_overlap_baseline_NOT_NLI"


def test_contradictory_nli_evidence_is_not_reported_as_support(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "The office is open on Sundays.")
    answer_id = base.create_answer("Opening?", "The office is open on Sundays.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        chunk_id = db.execute("SELECT id FROM evidence_chunks LIMIT 1").fetchone()[0]
    v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [
        {"evidence_chunk_id": chunk_id, "relationship": "SUPPORTS"}
    ])
    v2.validator.model_name = "test-model"
    v2.validator._pipeline = lambda **kwargs: {
        "labels": ["entailment", "contradiction", "neutral"], "scores": [0.02, 0.94, 0.04]
    }
    result = v2.validate_claim(answer_id, 0)
    assert result["status"] == "CONTRADICTED"


def test_revalidation_retrieves_current_alternative_evidence(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "The office is open on Sundays.")
    answer_id = base.create_answer("Opening?", "The office is open on Sundays.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        old_chunk = db.execute("SELECT id FROM evidence_chunks LIMIT 1").fetchone()[0]
    v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [{"evidence_chunk_id": old_chunk}])
    base.revise_source("policy", "The office is closed on Sundays.")
    v2.validator.model_name = "test-model"
    v2.validator._pipeline = lambda **kwargs: {
        "labels": ["entailment", "contradiction", "neutral"], "scores": [0.02, 0.94, 0.04]
    }
    result = v2.revalidate_answer(answer_id)
    assert result["revalidated_claims"] == 1
    assert result["decisions"][0]["status"] == "CONTRADICTED"
    assert len(v2.evidence_catalog()) == 1

def test_joint_group_does_not_pass_when_a_required_member_becomes_stale(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "The office opens at 9 AM. The office closes at 5 PM.")
    answer_id = base.create_answer("Hours?", "The office opens at 9 AM and the office closes at 5 PM.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
    v2.add_evidence_group(answer_id, 0, "JOINT", [
        {"evidence_chunk_id": ids[0]}, {"evidence_chunk_id": ids[1]}
    ])
    base.revise_source("policy", "The office opens at 10 AM. The office closes at 5 PM.")
    v2.validator.model_name = "test-model"
    v2.validator._pipeline = lambda **kwargs: {
        "labels": ["entailment", "contradiction", "neutral"], "scores": [0.94, 0.02, 0.04]
    }
    result = v2.validate_claim(answer_id, 0)
    assert result["status"] == "UNRESOLVED"
    assert result["groups"][0]["supported"] is False
    assert result["groups"][0]["stale_required_count"] == 1

def test_calibration_file_round_trip(tmp_path):
    source = tmp_path / "calibration-input.json"
    target = tmp_path / "calibration.json"
    source.write_text(json.dumps({
        "probabilities": [{"entailment": 0.8, "contradiction": 0.1, "neutral": 0.1}],
        "labels": ["entailment"],
    }), encoding="utf-8")
    report = fit_calibration_file(source, target)
    assert json.loads(target.read_text(encoding="utf-8"))["temperature"] == report["temperature"]
    assert TemperatureCalibrator.from_file(target).temperature == report["temperature"]

def test_nli_validator_marks_loaded_calibration_even_at_temperature_one(tmp_path, monkeypatch):
    calibration = tmp_path / "calibration.json"
    calibration.write_text(json.dumps({"temperature": 1.0}), encoding="utf-8")
    monkeypatch.setenv("ANSWERPATCH_NLI_CALIBRATION", str(calibration))
    validator = NLIValidator("test-model")
    validator._pipeline = lambda **kwargs: {
        "labels": ["entailment", "contradiction", "neutral"], "scores": [0.9, 0.05, 0.05]
    }
    result = validator.validate("Claim.", "Evidence.")
    assert result.calibrated is True

def test_alternative_group_rejects_dependent_chunks_from_same_document(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open weekdays. Support is available by phone.")
    answer_id = base.create_answer("Hours?", "Support is open weekdays.", "policy")
    v2.register_answer_claims(answer_id)
    with sqlite3.connect(base.db_path) as db:
        ids = [row[0] for row in db.execute("SELECT id FROM evidence_chunks ORDER BY id")]
    with pytest.raises(ValueError, match="independent logical source documents"):
        v2.add_evidence_group(answer_id, 0, "ALTERNATIVE", [
            {"evidence_chunk_id": ids[0]}, {"evidence_chunk_id": ids[1]}
        ])

def test_repair_proposals_require_nli_instead_of_promoting_lexical_overlap(tmp_path):
    base, v2 = _app(tmp_path)
    base.add_source("policy", "Support is open weekdays.")
    answer_id = base.create_answer("Hours?", "Support is open weekdays.", "policy")
    v2.register_answer_claims(answer_id)
    result = v2.propose_repairs(answer_id, 0)
    assert result["status"] == "NLI_REQUIRED"
    assert result["candidates"] == []

def test_nli_uses_clear_support_contradiction_and_neutral_hypotheses():
    validator = NLIValidator("test-model")
    def fake_pipeline(**kwargs):
        assert kwargs["candidate_labels"] == ["supports", "contradicts", "is neutral with respect to"]
        assert kwargs["hypothesis_template"].startswith("This evidence {} the following claim:")
        return {"labels": ["supports", "contradicts", "is neutral with respect to"],
                "scores": [0.91, 0.03, 0.06]}
    validator._pipeline = fake_pipeline
    result = validator.validate("The office is open.", "The office is open.")
    assert result.predicted == "entailment"
    assert result.entailment > 0.9
