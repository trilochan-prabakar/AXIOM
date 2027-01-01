"""Deterministic synthetic benchmark and evaluation for AXIOM V4.

This controlled fixture is a development benchmark, not a natural-language
generalization claim. Gold labels are generated from explicit transformations.
"""
from __future__ import annotations

import json
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable

from .text import normalize, tokens
from .v4 import reconcile_claims


def generate_synthetic_examples() -> list[dict]:
    services = ["portal", "registry", "dashboard", "gateway", "catalog"]
    city_pairs = [
        ("Chennai", "Bengaluru"),
        ("Pune", "Mumbai"),
        ("Delhi", "Jaipur"),
        ("Kochi", "Coimbatore"),
        ("Hyderabad", "Mysuru"),
    ]
    examples: list[dict] = []
    for index, service in enumerate(services):
        first_city, second_city = city_pairs[index]
        first_value = 8 + index * 4
        second_value = first_value + 7
        variant_split = "development" if index < 3 else ("calibration" if index == 3 else "test")

        def add(name: str, previous: list[str], current: list[str], gold: list[dict]) -> None:
            examples.append({
                "id": f"v4-{name}-{index + 1:02d}",
                "family": name,
                "split": variant_split,
                "previous": previous,
                "current": current,
                "gold": gold,
                "provenance": "synthetic_controlled_transformation",
            })

        add("unchanged", [f"The {service} supports {first_value} users."],
            [f"The {service} supports {first_value} users!"],
            [{"source_indices": [0], "target_indices": [0], "relation": "UNCHANGED"}])
        add("paraphrase", [f"The {service} supports {first_value} users."],
            [f"{first_value} users are supported by the {service}."],
            [{"source_indices": [0], "target_indices": [0], "relation": "PARAPHRASE"}])
        add("numeric_change", [f"The {service} supports {first_value} users."],
            [f"The {service} supports {second_value} users."],
            [{"source_indices": [0], "target_indices": [0], "relation": "FACTUAL_MODIFICATION"}])
        add("unit_change", [f"The {service} retains data for {first_value} days."],
            [f"The {service} retains data for {first_value} weeks."],
            [{"source_indices": [0], "target_indices": [0], "relation": "FACTUAL_MODIFICATION"}])
        add("comparator_change", [f"The {service} supports at least {first_value} users."],
            [f"The {service} supports at most {first_value} users."],
            [{"source_indices": [0], "target_indices": [0], "relation": "FACTUAL_MODIFICATION"}])
        add("temporal_change", [f"The {service} remains active until June 2027."],
            [f"The {service} remains active until July 2027."],
            [{"source_indices": [0], "target_indices": [0], "relation": "QUALIFICATION"}])
        add("geographic_change", [f"The {service} is available in {first_city}."],
            [f"The {service} is available in {second_city}."],
            [{"source_indices": [0], "target_indices": [0], "relation": "QUALIFICATION"}])
        add("scope_change", [f"Users can access the {service}."],
            [f"Only users can access the {service}."],
            [{"source_indices": [0], "target_indices": [0], "relation": "QUALIFICATION"}])
        add("condition_change", [f"Users can access the {service}."],
            [f"Users can access the {service} only if authenticated."],
            [{"source_indices": [0], "target_indices": [0], "relation": "QUALIFICATION"}])
        add("contradiction", [f"The {service} is available."],
            [f"The {service} is not available."],
            [{"source_indices": [0], "target_indices": [0], "relation": "CONTRADICTION"}])
        add("modality_change", [f"The {service} can accept applications."],
            [f"The {service} must accept applications."],
            [{"source_indices": [0], "target_indices": [0], "relation": "POLARITY_OR_MODALITY_CHANGE"}])
        add("split", [f"The {service} is available in {first_city} and {second_city}."],
            [f"The {service} is available in {first_city}.",
             f"The {service} is available in {second_city}."],
            [{"source_indices": [0], "target_indices": [0, 1], "relation": "SPLIT"}])
        add("merge", [f"The {service} is available in {first_city}.",
                     f"The {service} is available in {second_city}."],
            [f"The {service} is available in {first_city} and {second_city}."],
            [{"source_indices": [0, 1], "target_indices": [0], "relation": "MERGE"}])
        add("supersession", [f"The {service} supports {first_value} users."],
            [f"The {service} replaces the previous limit and supports {second_value} users."],
            [{"source_indices": [0], "target_indices": [0], "relation": "SUPERSESSION"}])
        add("withdrawal_new", [f"The {service} is available in {first_city}."],
            [f"The policy applies to external contractors."],
            [{"source_indices": [0], "target_indices": [], "relation": "WITHDRAWAL"},
             {"source_indices": [], "target_indices": [0], "relation": "NEW"}])
        add("new", [], [f"The {service} is available in {first_city}."],
            [{"source_indices": [], "target_indices": [0], "relation": "NEW"}])
        add("withdrawal", [f"The {service} is available in {first_city}."], [],
            [{"source_indices": [0], "target_indices": [], "relation": "WITHDRAWAL"}])
    return examples


def write_synthetic_benchmark(path: str | Path) -> dict:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    examples = generate_synthetic_examples()
    destination.write_text(
        "".join(json.dumps(item, sort_keys=True) + "\n" for item in examples),
        encoding="utf-8",
    )
    return {"path": str(destination), "examples": len(examples), "format": "jsonl"}


def _edge(item: dict) -> tuple[tuple[int, ...], tuple[int, ...], str]:
    return (
        tuple(item.get("source_indices", ())),
        tuple(item.get("target_indices", ())),
        item["relation"],
    )


def _exact_baseline(previous: list[str], current: list[str]) -> list[dict]:
    remaining = list(range(len(current)))
    result = []
    for old_index, old in enumerate(previous):
        match = next((j for j in remaining if normalize(old) == normalize(current[j])), None)
        if match is None:
            result.append({"source_indices": [old_index], "target_indices": [], "relation": "WITHDRAWAL"})
        else:
            remaining.remove(match)
            result.append({"source_indices": [old_index], "target_indices": [match], "relation": "UNCHANGED"})
    result.extend({"source_indices": [], "target_indices": [j], "relation": "NEW"} for j in remaining)
    return result


def _fuzzy_baseline(previous: list[str], current: list[str], threshold: float = 0.52) -> list[dict]:
    pairs = []
    for i, old in enumerate(previous):
        for j, new in enumerate(current):
            lexical = len(tokens(old) & tokens(new)) / max(1, len(tokens(old) | tokens(new)))
            sequence = SequenceMatcher(None, normalize(old), normalize(new)).ratio()
            pairs.append((0.65 * lexical + 0.35 * sequence, i, j))
    pairs.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_old, used_new, result = set(), set(), []
    for score, i, j in pairs:
        if score < threshold or i in used_old or j in used_new:
            continue
        result.append({"source_indices": [i], "target_indices": [j], "relation": "PARAPHRASE"})
        used_old.add(i)
        used_new.add(j)
    result.extend({"source_indices": [i], "target_indices": [], "relation": "WITHDRAWAL"}
                  for i in range(len(previous)) if i not in used_old)
    result.extend({"source_indices": [], "target_indices": [j], "relation": "NEW"}
                  for j in range(len(current)) if j not in used_new)
    return result


def _scores(examples: list[dict], predictions: list[list[dict]]) -> dict:
    labels = sorted({edge["relation"] for example in examples for edge in example["gold"]} |
                    {edge["relation"] for items in predictions for edge in items})
    counts = {label: {"tp": 0, "fp": 0, "fn": 0} for label in labels}
    exact_examples = 0
    for example, predicted in zip(examples, predictions):
        gold_set = {_edge(item) for item in example["gold"]}
        predicted_set = {_edge(item) for item in predicted}
        if gold_set == predicted_set:
            exact_examples += 1
        for label in labels:
            gold_label = {edge for edge in gold_set if edge[2] == label}
            pred_label = {edge for edge in predicted_set if edge[2] == label}
            counts[label]["tp"] += len(gold_label & pred_label)
            counts[label]["fp"] += len(pred_label - gold_label)
            counts[label]["fn"] += len(gold_label - pred_label)
    f1s = []
    for label, values in counts.items():
        tp, fp, fn = values["tp"], values["fp"], values["fn"]
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        values.update({"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)})
        if tp + fn:
            f1s.append(f1)
    total_tp = sum(value["tp"] for value in counts.values())
    total_fp = sum(value["fp"] for value in counts.values())
    total_fn = sum(value["fn"] for value in counts.values())
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 0.0
    return {
        "example_exact_match": round(exact_examples / len(examples), 4) if examples else 0.0,
        "micro_precision": round(precision, 4),
        "micro_recall": round(recall, 4),
        "micro_f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else 0.0,
        "per_relation": counts,
    }


def evaluate_examples(examples: Iterable[dict], *, threshold: float = 0.48) -> dict:
    rows = list(examples)
    if not rows:
        raise ValueError("benchmark contains no examples")
    proposed = [
        reconcile_claims(row["previous"], row["current"], threshold=threshold)["transitions"]
        for row in rows
    ]
    exact = [_exact_baseline(row["previous"], row["current"]) for row in rows]
    fuzzy = [_fuzzy_baseline(row["previous"], row["current"]) for row in rows]
    return {
        "benchmark": "AXIOM V4 controlled synthetic benchmark",
        "benchmark_status": "development_fixture_not_natural_language_generalization_evidence",
        "examples": len(rows),
        "split_counts": {
            name: sum(1 for row in rows if row.get("split") == name)
            for name in ("development", "calibration", "test")
        },
        "methods": {
            "exact_normalized": _scores(rows, exact),
            "fuzzy_greedy": _scores(rows, fuzzy),
            "axiom_v4": _scores(rows, proposed),
        },
    }


def evaluate_file(path: str | Path, *, threshold: float = 0.48) -> dict:
    source = Path(path)
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    return evaluate_examples(rows, threshold=threshold)
