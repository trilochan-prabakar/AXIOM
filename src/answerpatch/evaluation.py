"""Small deterministic benchmark harness for the V1 maintenance baseline."""
from __future__ import annotations
import json
import tempfile
from pathlib import Path
from .engine import AnswerPatch


def binary_metrics(expected: list[bool], predicted: list[bool]) -> dict:
    if len(expected) != len(predicted) or not expected:
        raise ValueError("Expected and predicted labels must be non-empty and have equal length")
    tp = sum(e and p for e, p in zip(expected, predicted))
    fp = sum((not e) and p for e, p in zip(expected, predicted))
    fn = sum(e and (not p) for e, p in zip(expected, predicted))
    tn = sum((not e) and (not p) for e, p in zip(expected, predicted))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn,
        "precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
        "unaffected_claim_preservation": round(tn / (tn + fp), 4) if tn + fp else 0.0,
    }


def run_reference_benchmark() -> dict:
    """Run a controlled two-claim revision scenario; this is a smoke benchmark, not a general claim."""
    with tempfile.TemporaryDirectory(prefix="answerpatch-eval-") as directory:
        app = AnswerPatch(Path(directory) / "evaluation.db")
        app.add_source("policy", "Support is open Monday to Friday. Replies take two days.")
        answer_id = app.create_answer(
            "What are support hours and response time?",
            "Support is open Monday to Friday. Replies take two days.",
            "policy",
        )
        app.revise_source(
            "policy", "Support is open Tuesday to Friday. Replies take two days."
        )
        maintenance = app.maintain(answer_id)
        predicted = [item["status"] == "UNRESOLVED" for item in maintenance["decisions"]]
        expected = [True, False]
        return {
            "benchmark": "v1-controlled-source-revision-smoke-test",
            "method": "deterministic_lexical_baseline",
            "note": "One hand-authored scenario; do not interpret as a general performance estimate.",
            "metrics": binary_metrics(expected, predicted),
            "expected_affected": expected,
            "predicted_affected": predicted,
            "decisions": maintenance["decisions"],
        }


def write_report(path: str | Path) -> dict:
    result = run_reference_benchmark()
    Path(path).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
