"""Labelled source-evolution evaluation for the conservative V3 validation baseline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from answerpatch.validation import validate_claim_against_any


def _metrics(expected: list[str], predicted: list[str]) -> dict:
    if len(expected) != len(predicted) or not expected:
        raise ValueError("Expected and predicted labels must be non-empty and aligned")
    labels = ("SUPPORTED", "UNRESOLVED")
    matrix = {
        label: {
            "correct": sum(e == label and p == label for e, p in zip(expected, predicted)),
            "total": sum(e == label for e in expected),
        }
        for label in labels
    }
    return {
        "accuracy": round(sum(e == p for e, p in zip(expected, predicted)) / len(expected), 4),
        "per_class": {
            label: {
                "recall": round(values["correct"] / values["total"], 4) if values["total"] else 0.0,
                "support": values["total"],
            }
            for label, values in matrix.items()
        },
    }


def run_evaluation(dataset_path: str | Path) -> dict:
    cases = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("Evaluation dataset must be a non-empty list")
    expected, selective, full, details = [], [], [], []
    selective_checks = 0
    for case in cases:
        expected_status = case["expected_status"]
        if expected_status not in {"SUPPORTED", "UNRESOLVED"}:
            raise ValueError(f"Invalid expected status in {case.get('id')}")
        if case["source_changed"]:
            selective_result = validate_claim_against_any(case["claim"], [case["current_evidence"]])
            selective_status = selective_result["status"]
            selective_checks += 1
        else:
            selective_status = "SUPPORTED"
            selective_result = {"method": "preserved_unchanged_source"}
        full_result = validate_claim_against_any(case["claim"], [case["current_evidence"]])
        full_status = full_result["status"]
        expected.append(expected_status)
        selective.append(selective_status)
        full.append(full_status)
        details.append({
            "id": case["id"],
            "change_type": case["change_type"],
            "expected": expected_status,
            "selective": selective_status,
            "full_revalidation": full_status,
            "selective_method": selective_result.get("method"),
            "full_method": full_result.get("method"),
        })
    return {
        "benchmark": "answerpatch-v3-labelled-source-evolution-baseline",
        "method": "normalized exact evidence match; no semantic NLI claim",
        "limitations": [
            "Small hand-labelled deterministic fixture, not a representative production dataset.",
            "The full baseline revalidates every claim; the selective baseline revalidates only claims whose source changed.",
            "Without a configured NLI model, non-exact paraphrases remain unresolved.",
            "Results are workflow regression evidence, not generalized factuality or accuracy claims.",
        ],
        "dataset": {"cases": len(cases), "change_types": sorted({case["change_type"] for case in cases})},
        "efficiency": {
            "selective_checks": selective_checks,
            "full_revalidation_checks": len(cases),
            "checks_avoided": len(cases) - selective_checks,
        },
        "selective_metrics": _metrics(expected, selective),
        "full_revalidation_metrics": _metrics(expected, full),
        "cases": details,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path("examples/v3_source_evolution_cases.json"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_evaluation(args.dataset)
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
