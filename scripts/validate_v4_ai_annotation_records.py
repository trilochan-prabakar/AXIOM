"""Validate the checked-in AXIOM V4 AI annotation evidence bundle.

This checks provenance and structural consistency only. It cannot establish
semantic correctness, blinding, model independence, or ground-truth quality.
"""
from __future__ import annotations

import json
from pathlib import Path

from axiom.v4_dataset import CANONICAL_RELATIONS, load_jsonl

ROOT = Path(__file__).resolve().parents[1]


def read_jsonl(path: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines() if line.strip()]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"AI annotation evidence validation failed: {message}")


def graph(row: dict) -> tuple:
    return (
        tuple(row.get("source_indices", [])),
        tuple(row.get("target_indices", [])),
        row.get("relation"),
    )


def main() -> None:
    dataset_paths = [
        "data/v4_researcher_pilot.jsonl",
        "data/v4_public_source_seed.jsonl",
        "data/v4_kubernetes_source_seed.jsonl",
        "data/v4_python_source_seed.jsonl",
    ]
    corpus = [episode for path in dataset_paths for episode in load_jsonl(ROOT / path)]
    episode_by_id = {episode["id"]: episode for episode in corpus}
    require(len(episode_by_id) == len(corpus), "duplicate episode IDs in corpus")

    pass_a = read_jsonl("research/v4_ai_annotation_pass_a.jsonl")
    pass_b = read_jsonl("research/v4_ai_annotation_pass_b.jsonl")
    expected = set(episode_by_id)
    for name, records in (("pass A", pass_a), ("pass B", pass_b)):
        ids = [record.get("episode_id") for record in records]
        require(len(ids) == len(set(ids)), f"duplicate episode IDs in {name}")
        require(set(ids) == expected, f"{name} coverage differs from the 41-episode corpus")
        for record in records:
            episode = episode_by_id[record["episode_id"]]
            require(record.get("relation") in CANONICAL_RELATIONS,
                    f"{record['episode_id']}: non-canonical relation in {name}")
            require(record.get("annotator_id") in {"ai-review-pass-A", "ai-review-pass-B"},
                    f"{record['episode_id']}: unexpected reviewer in {name}")
            require(isinstance(record.get("source_indices"), list)
                    and isinstance(record.get("target_indices"), list),
                    f"{record['episode_id']}: missing endpoint arrays in {name}")
            require(all(type(i) is int and 0 <= i < len(episode["previous"])
                        for i in record["source_indices"]),
                    f"{record['episode_id']}: invalid source endpoint in {name}")
            require(all(type(i) is int and 0 <= i < len(episode["current"])
                        for i in record["target_indices"]),
                    f"{record['episode_id']}: invalid target endpoint in {name}")
            require(isinstance(record.get("rationale"), str) and record["rationale"].strip(),
                    f"{record['episode_id']}: missing rationale in {name}")

    a_by_id = {row["episode_id"]: row for row in pass_a}
    b_by_id = {row["episode_id"]: row for row in pass_b}
    disagreements = [episode_id for episode_id in expected
                     if graph(a_by_id[episode_id]) != graph(b_by_id[episode_id])]
    require(not disagreements, f"pass graph disagreements: {sorted(disagreements)}")

    legacy_agreement = json.loads((ROOT / "research/v4_ai_annotation_agreement.json").read_text(encoding="utf-8"))
    legacy_adjudication = json.loads((ROOT / "research/v4_ai_annotation_adjudication.json").read_text(encoding="utf-8"))
    python_adjudication = json.loads((ROOT / "research/v4_ai_annotation_python_adjudication.json").read_text(encoding="utf-8"))
    legacy_ids = {row["episode_id"] for row in legacy_adjudication["episodes_detail"]}
    python_ids = {row["episode_id"] for row in python_adjudication["episodes_detail"]}
    python_corpus_ids = {row["id"] for row in load_jsonl(ROOT / "data/v4_python_source_seed.jsonl")}
    require(legacy_agreement["episodes"] == 30 and len(legacy_ids) == 30,
            "original 30-episode agreement/adjudication record is incomplete")
    require(legacy_ids | python_ids == expected and not (legacy_ids & python_ids),
            "the 30-episode and Python adjudication records do not partition the corpus")
    require(python_ids == python_corpus_ids and len(python_ids) == 11,
            "Python adjudication does not cover exactly the 11 Python episodes")
    require("same-assistant-model" in python_adjudication.get("annotation_method", ""),
            "Python review provenance does not disclose same-model dependence")
    require("non-blind" in python_adjudication.get("annotation_method", ""),
            "Python review provenance does not disclose non-blind review")

    for row in python_adjudication["episodes_detail"]:
        episode_id = row["episode_id"]
        require(row["pass_agreement"] is True, f"{episode_id}: adjudication pass disagreement")
        require(row["relation"] == a_by_id[episode_id]["relation"] == b_by_id[episode_id]["relation"],
                f"{episode_id}: adjudicated relation differs from review passes")
        require(row["adjudication_status"] == "provisional_ai_review_consensus",
                f"{episode_id}: invalid provisional adjudication status")

    python_rows = load_jsonl(ROOT / "data/v4_python_source_seed.jsonl")
    require(all(row.get("annotation_status") == "ai_assisted_provisional" for row in python_rows),
            "Python source-seed labels must remain AI-assisted provisional")

    print(
        "AXIOM V4 AI annotation evidence: PASS; "
        f"{len(corpus)} corpus episodes; {len(pass_a)} pass-A records; "
        f"{len(pass_b)} pass-B records; 30 original adjudication records; "
        f"{len(python_ids)} Python AI-adjudication records; "
        "41/41 exact same-model review graph agreement. "
        "Structural/provenance validation only; not independent ground truth."
    )


if __name__ == "__main__":
    main()
