from pathlib import Path

from axiom.v4 import reconcile_claims
from axiom.v4_dataset import load_jsonl, validate_examples

ROOT = Path(__file__).resolve().parents[1]


def test_go_source_disjoint_seed_has_provenance_and_valid_graphs():
    episodes = load_jsonl(ROOT / "data/v4_go_source_disjoint_test.jsonl")
    assert len(episodes) == 4
    assert {episode["split"] for episode in episodes} == {"test"}
    assert {episode["source_group"] for episode in episodes} == {
        "go-1.22-to-1.23-release-notes"
    }
    assert all(episode["annotation_status"] == "ai_assisted_provisional" for episode in episodes)
    assert all(episode["source"]["url"] == "https://go.dev/doc/go1.23" for episode in episodes)
    assert all(episode.get("source_history") for episode in episodes)
    validate_examples(episodes)

    for episode in episodes:
        result = reconcile_claims(episode["previous"], episode["current"], threshold=0.48)
        assert isinstance(result["transitions"], list)
