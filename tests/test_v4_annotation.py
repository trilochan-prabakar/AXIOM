from copy import deepcopy

import pytest

from axiom.v4_annotation import (
    build_annotation_packet,
    compare_annotation_submissions,
    validate_annotation_submission,
)
from axiom.v4_dataset import V4DatasetValidationError


def _episode(episode_id="ep-1"):
    return {
        "id": episode_id,
        "split": "development",
        "provenance": "researcher_authored",
        "source_group": f"source-{episode_id}",
        "scenario_family": f"family-{episode_id}",
        "annotation_status": "researcher_labelled",
        "previous": ["The service supports 20 users."],
        "current": ["The service supports 30 users."],
        "gold": [{
            "source_indices": [0],
            "target_indices": [0],
            "relation": "FACTUAL_MODIFICATION",
            "rationale": "The numeric value changes.",
        }],
    }


def _submission(packet, annotator, relation="FACTUAL_MODIFICATION"):
    rows = deepcopy(packet)
    for row in rows:
        row["annotator_id"] = annotator
        row["gold"] = [{
            "source_indices": [0],
            "target_indices": [0],
            "relation": relation,
            "rationale": "The submitted label is supported by the claim text.",
        }]
    return rows


def test_blind_packet_is_deterministic_and_excludes_gold():
    rows = [_episode("b"), _episode("a")]
    first = build_annotation_packet(rows, annotator_id="annotator-A")
    second = build_annotation_packet(rows, annotator_id="annotator-A")

    assert first == second
    assert [row["episode_id"] for row in first] == ["a", "b"]
    assert all(row["gold"] is None for row in first)
    assert all("rationale" not in row for row in first)
    assert all(len(row["episode_sha256"]) == 64 for row in first)


def test_submission_validation_accepts_valid_single_annotator_packet():
    packet = build_annotation_packet([_episode()], annotator_id="annotator-A")
    submission = _submission(packet, "annotator-A")

    result = validate_annotation_submission(packet, submission)

    assert result["episodes"] == 1
    assert result["annotator_id"] == "annotator-A"
    assert result["semantic_correctness_verified"] is False


def test_submission_rejects_packet_tampering_and_missing_episodes():
    packet = build_annotation_packet([_episode(), _episode("ep-2")], annotator_id="annotator-A")
    submission = _submission(packet, "annotator-A")
    submission[0]["episode_sha256"] = "0" * 64

    with pytest.raises(V4DatasetValidationError, match="packet hash mismatch"):
        validate_annotation_submission(packet, submission)

    with pytest.raises(V4DatasetValidationError, match="coverage mismatch"):
        validate_annotation_submission(packet, submission[:1])


def test_submission_requires_exact_span_for_observed_qualifier():
    packet = build_annotation_packet([_episode()], annotator_id="annotator-A")
    submission = _submission(packet, "annotator-A")
    submission[0]["qualifier_assessments"] = [{
        "side": "current",
        "claim_index": 0,
        "family": "numeric",
        "status": "OBSERVED",
    }]

    with pytest.raises(V4DatasetValidationError, match="requires an exact span"):
        validate_annotation_submission(packet, submission)


def test_submission_validates_qualifier_index_and_status():
    packet = build_annotation_packet([_episode()], annotator_id="annotator-A")
    submission = _submission(packet, "annotator-A")
    submission[0]["qualifier_assessments"] = [{
        "side": "current",
        "claim_index": 0,
        "family": "numeric",
        "status": "OBSERVED",
        "span": "30 users",
        "value": "30",
    }]

    assert validate_annotation_submission(packet, submission)["qualifier_assessments"] == 1


def test_agreement_reports_perfect_agreement_and_kappa():
    packet = build_annotation_packet([_episode("ep-1"), _episode("ep-2")], annotator_id="A")
    first = _submission(packet, "A")
    second = _submission(packet, "B")

    result = compare_annotation_submissions(first, second)

    assert result["exact_graph_agreement"] == 1.0
    # Identical single-category marginals make expected agreement 1.0,
    # so Cohen's kappa is mathematically undefined (0/0).
    assert result["cohens_kappa_nominal_episode_graph"] is None
    assert result["kappa_status"] == "undefined_perfect_marginal_agreement"


def test_agreement_detects_disagreement_and_requires_distinct_annotators():
    packet = build_annotation_packet([_episode("ep-1"), _episode("ep-2")], annotator_id="A")
    first = _submission(packet, "A")
    second = _submission(packet, "B", relation="QUALIFICATION")

    result = compare_annotation_submissions(first, second)
    assert result["exact_graph_agreement"] == 0.0
    assert result["cohens_kappa_nominal_episode_graph"] == 0.0

    with pytest.raises(V4DatasetValidationError, match="two distinct"):
        compare_annotation_submissions(first, first)
