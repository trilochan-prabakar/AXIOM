from answerpatch import validation
from answerpatch.nli import NLIResult


class FakeValidator:
    available = True

    def __init__(self, result):
        self.result = result

    def validate(self, claim, evidence):
        return self.result


def test_exact_match_supports_without_claiming_semantic_nli(monkeypatch):
    monkeypatch.delenv("ANSWERPATCH_NLI_MODEL", raising=False)
    result = validation.validate_claim_against_evidence("The period is 30 days [E1].", "The period is 30 days.")
    assert result["status"] == "SUPPORTED"
    assert result["method"] == "normalized_exact_match"


def test_optional_nli_requires_conservative_thresholds(monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_NLI_MODEL", "test-model")
    monkeypatch.setenv("ANSWERPATCH_NLI_ENTAILMENT_THRESHOLD", "0.90")
    monkeypatch.setenv("ANSWERPATCH_NLI_CONTRADICTION_THRESHOLD", "0.05")
    strong = NLIResult(0.96, 0.01, 0.03, "entailment", "test-nli", True)
    monkeypatch.setattr(validation, "_validator", lambda *args: FakeValidator(strong))
    result = validation.validate_claim_against_evidence("Retention lasts 30 days.", "The retention window is thirty days.")
    assert result["status"] == "SUPPORTED"

    weak = NLIResult(0.72, 0.03, 0.25, "entailment", "test-nli", False)
    monkeypatch.setattr(validation, "_validator", lambda *args: FakeValidator(weak))
    result = validation.validate_claim_against_evidence("Retention lasts 30 days.", "The retention window is thirty days.")
    assert result["status"] == "UNRESOLVED"

def test_joint_only_support_is_not_promoted_to_supported(monkeypatch):
    monkeypatch.delenv("ANSWERPATCH_NLI_MODEL", raising=False)
    result = validation.validate_claim_against_any(
        "Access requires MFA for all administrators.",
        ["Access requires MFA", "for all administrators."],
    )
    assert result["status"] == "UNRESOLVED"
    assert result["method"] == "no_exact_match_no_nli"


def test_high_contradiction_nli_result_remains_unresolved(monkeypatch):
    monkeypatch.setenv("ANSWERPATCH_NLI_MODEL", "test-model")
    monkeypatch.setenv("ANSWERPATCH_NLI_ENTAILMENT_THRESHOLD", "0.90")
    monkeypatch.setenv("ANSWERPATCH_NLI_CONTRADICTION_THRESHOLD", "0.05")
    contradiction = NLIResult(0.01, 0.97, 0.02, "contradiction", "test-nli", True)
    monkeypatch.setattr(validation, "_validator", lambda *args: FakeValidator(contradiction))
    result = validation.validate_claim_against_evidence(
        "Backups are encrypted.", "Backups are not encrypted."
    )
    assert result["status"] == "UNRESOLVED"
    assert result["contradiction"] == 0.97
