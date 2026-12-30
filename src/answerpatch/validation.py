"""Conservative V3 claim-to-evidence validation."""
from __future__ import annotations
import os
import re
from functools import lru_cache
from .nli import NLIValidator
from .text import normalize


@lru_cache(maxsize=4)
def _validator(model_name: str | None, calibration_path: str | None, temperature: str) -> NLIValidator:
    return NLIValidator(model_name=model_name, temperature=float(temperature))


def _without_citations(claim: str) -> str:
    return re.sub(r"\s*\[E\d+\]", "", claim, flags=re.IGNORECASE).strip()


def validate_claim_against_evidence(claim: str, evidence: str) -> dict:
    """Exact normalized support first; optional NLI only when explicitly configured."""
    clean_claim = _without_citations(claim)
    normalized_claim = normalize(clean_claim)
    normalized_evidence = normalize(evidence)
    if normalized_claim and normalized_claim in normalized_evidence:
        return {
            "status": "SUPPORTED",
            "method": "normalized_exact_match",
            "entailment": 1.0,
            "contradiction": 0.0,
            "neutral": 0.0,
            "calibrated": True,
        }

    validator = _validator(
        os.getenv("ANSWERPATCH_NLI_MODEL"),
        os.getenv("ANSWERPATCH_NLI_CALIBRATION"),
        os.getenv("ANSWERPATCH_NLI_TEMPERATURE", "1.0"),
    )
    if not validator.available:
        return {
            "status": "UNRESOLVED",
            "method": "no_exact_match_no_nli",
            "reason": "No exact evidence match and no NLI model is configured",
        }

    try:
        result = validator.validate(clean_claim, evidence)
    except Exception as exc:
        return {
            "status": "UNRESOLVED",
            "method": "nli_error",
            "reason": f"{type(exc).__name__}: {exc}",
        }

    try:
        entailment_threshold = float(os.getenv("ANSWERPATCH_NLI_ENTAILMENT_THRESHOLD", "0.90"))
        contradiction_threshold = float(os.getenv("ANSWERPATCH_NLI_CONTRADICTION_THRESHOLD", "0.05"))
        if not (0.0 <= entailment_threshold <= 1.0 and 0.0 <= contradiction_threshold <= 1.0):
            raise ValueError("NLI thresholds must be between 0 and 1")
    except ValueError as exc:
        return {"status": "UNRESOLVED", "method": "invalid_nli_threshold", "reason": str(exc)}
    supported = (
        result.predicted == "entailment"
        and result.entailment >= entailment_threshold
        and result.contradiction <= contradiction_threshold
    )
    return {
        "status": "SUPPORTED" if supported else "UNRESOLVED",
        "method": result.method,
        "entailment": result.entailment,
        "contradiction": result.contradiction,
        "neutral": result.neutral,
        "calibrated": result.calibrated,
        "temperature": getattr(getattr(validator, "calibrator", None), "temperature", float(os.getenv("ANSWERPATCH_NLI_TEMPERATURE", "1.0"))),
        "entailment_threshold": entailment_threshold,
        "contradiction_threshold": contradiction_threshold,
        "reason": None if supported else "NLI did not meet conservative support thresholds",
    }


def validate_claim_against_any(claim: str, evidence_items: list[str]) -> dict:
    """One individually sufficient source may support a claim; joint reasoning stays unresolved."""
    results = [validate_claim_against_evidence(claim, item) for item in evidence_items]
    supported = next((item for item in results if item["status"] == "SUPPORTED"), None)
    if supported is not None:
        return supported
    return results[0] if results else {
        "status": "UNRESOLVED",
        "method": "no_cited_evidence",
        "reason": "No cited evidence was supplied",
    }
