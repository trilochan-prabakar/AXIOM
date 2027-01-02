"""Blind annotation packet and inter-annotator agreement utilities for AXIOM V4.

These utilities prepare human annotation work; they do not create independent
labels, verify annotator independence, or establish semantic correctness.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from typing import Any, Iterable

from .v4_dataset import CANONICAL_RELATIONS, V4DatasetValidationError, validate_examples

PACKET_VERSION = "1.0"
QUALIFIER_FAMILIES = {
    "numeric", "temporal", "geographic", "scope", "condition",
    "polarity", "modality", "entity_relation",
}
QUALIFIER_STATUSES = {"OBSERVED", "EXPLICITLY_ABSENT", "UNASSESSED"}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _episode_hash(row: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(row).encode("utf-8")).hexdigest()


def build_annotation_packet(
    examples: Iterable[dict[str, Any]],
    *,
    annotator_id: str,
) -> list[dict[str, Any]]:
    """Create a blind, deterministic packet without exposing gold transitions."""
    if not isinstance(annotator_id, str) or not annotator_id.strip():
        raise V4DatasetValidationError("annotator_id must be a non-empty string")
    rows = list(examples)
    validate_examples(rows)
    packet = []
    for row in sorted(rows, key=lambda item: item["id"]):
        packet.append({
            "packet_version": PACKET_VERSION,
            "episode_id": row["id"],
            "episode_sha256": _episode_hash(row),
            "annotator_id": annotator_id,
            "split": row["split"],
            "provenance": row["provenance"],
            "source_group": row["source_group"],
            "scenario_family": row["scenario_family"],
            "source": row.get("source"),
            "previous": row["previous"],
            "current": row["current"],
            "qualifier_assessments": [],
            "gold": None,
        })
    return packet


def validate_annotation_submission(
    packet: Iterable[dict[str, Any]],
    submission: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Validate one annotator's submission against a blind packet."""
    packet_rows = list(packet)
    submitted_rows = list(submission)
    expected = {row["episode_id"]: row for row in packet_rows}
    if len(expected) != len(packet_rows):
        raise V4DatasetValidationError("packet contains duplicate episode IDs")
    submitted_ids = [row.get("episode_id") for row in submitted_rows]
    if len(submitted_ids) != len(set(submitted_ids)):
        raise V4DatasetValidationError("submission contains duplicate episode IDs")
    if set(submitted_ids) != set(expected):
        missing = sorted(set(expected) - set(submitted_ids))
        extra = sorted(set(submitted_ids) - set(expected))
        raise V4DatasetValidationError(
            f"submission episode coverage mismatch; missing={missing}, extra={extra}"
        )

    annotators = set()
    adapted = []
    for row in submitted_rows:
        if not isinstance(row, dict):
            raise V4DatasetValidationError("submission rows must be objects")
        episode_id = row["episode_id"]
        source = expected[episode_id]
        if row.get("packet_version") != PACKET_VERSION:
            raise V4DatasetValidationError(f"{episode_id}: unsupported packet_version")
        if row.get("episode_sha256") != source["episode_sha256"]:
            raise V4DatasetValidationError(f"{episode_id}: packet hash mismatch")
        annotator = row.get("annotator_id")
        if not isinstance(annotator, str) or not annotator.strip():
            raise V4DatasetValidationError(f"{episode_id}: annotator_id is required")
        annotators.add(annotator)
        if row.get("source_group") != source["source_group"] or row.get("scenario_family") != source["scenario_family"]:
            raise V4DatasetValidationError(f"{episode_id}: packet context was modified")
        qualifiers = row.get("qualifier_assessments", [])
        if not isinstance(qualifiers, list):
            raise V4DatasetValidationError(f"{episode_id}: qualifier_assessments must be a list")
        for item in qualifiers:
            if not isinstance(item, dict):
                raise V4DatasetValidationError(f"{episode_id}: qualifier assessment must be an object")
            if item.get("side") not in {"previous", "current"}:
                raise V4DatasetValidationError(f"{episode_id}: invalid qualifier side")
            claim_key = item["side"]
            index = item.get("claim_index")
            if type(index) is not int or not 0 <= index < len(source[claim_key]):
                raise V4DatasetValidationError(f"{episode_id}: qualifier claim_index out of range")
            if item.get("family") not in QUALIFIER_FAMILIES:
                raise V4DatasetValidationError(f"{episode_id}: unsupported qualifier family")
            if item.get("status") not in QUALIFIER_STATUSES:
                raise V4DatasetValidationError(f"{episode_id}: unsupported qualifier status")
            span = item.get("span")
            if item["status"] == "OBSERVED" and (not isinstance(span, str) or not span.strip()):
                raise V4DatasetValidationError(f"{episode_id}: OBSERVED qualifier requires an exact span")
        edges = row.get("gold")
        if not isinstance(edges, list) or not edges:
            raise V4DatasetValidationError(f"{episode_id}: gold transition edges are required")
        adapted.append({
            "id": episode_id,
            "split": source["split"],
            "provenance": source["provenance"],
            "source_group": source["source_group"],
            "scenario_family": source["scenario_family"],
            "annotation_status": "independently_annotated",
            "previous": source["previous"],
            "current": source["current"],
            "gold": edges,
        })
    validate_examples(adapted)
    if len(annotators) != 1:
        raise V4DatasetValidationError("one submission must contain exactly one annotator_id")
    return {
        "episodes": len(adapted),
        "annotator_id": next(iter(annotators)),
        "qualifier_assessments": sum(len(row.get("qualifier_assessments", [])) for row in submitted_rows),
        "structural_validation_passed": True,
        "semantic_correctness_verified": False,
        "independence_verified": False,
    }


def _graph_label(row: dict[str, Any]) -> str:
    edges = sorted(
        (
            tuple(edge["source_indices"]),
            tuple(edge["target_indices"]),
            edge["relation"],
        )
        for edge in row["gold"]
    )
    return _canonical_json(edges)


def compare_annotation_submissions(
    first: Iterable[dict[str, Any]],
    second: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Compute exact graph agreement and nominal Cohen's kappa by episode."""
    left = {row["episode_id"]: row for row in first}
    right = {row["episode_id"]: row for row in second}
    if not left or set(left) != set(right):
        raise V4DatasetValidationError("annotator submissions must cover the same non-empty episode set")
    left_ids = {row.get("annotator_id") for row in left.values()}
    right_ids = {row.get("annotator_id") for row in right.values()}
    if len(left_ids) != 1 or len(right_ids) != 1 or left_ids == right_ids:
        raise V4DatasetValidationError("agreement requires two distinct annotator IDs")
    labels_a = [_graph_label(left[key]) for key in sorted(left)]
    labels_b = [_graph_label(right[key]) for key in sorted(right)]
    n = len(labels_a)
    observed = sum(a == b for a, b in zip(labels_a, labels_b)) / n
    categories = set(labels_a) | set(labels_b)
    count_a, count_b = Counter(labels_a), Counter(labels_b)
    expected = sum((count_a[label] / n) * (count_b[label] / n) for label in categories)
    kappa = (observed - expected) / (1 - expected) if expected < 1 else None
    return {
        "episodes": n,
        "annotators": [next(iter(left_ids)), next(iter(right_ids))],
        "exact_graph_agreement": round(observed, 6),
        "cohens_kappa_nominal_episode_graph": round(kappa, 6) if kappa is not None else None,
        "kappa_status": "defined" if kappa is not None else "undefined_perfect_marginal_agreement",
        "interpretation_note": "Agreement statistic only; does not establish annotator expertise, independence, or gold-label correctness.",
    }
