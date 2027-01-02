from pathlib import Path

from axiom.v4 import reconcile_claims
from axiom.v4_dataset import load_jsonl, validate_dataset

ROOT = Path(__file__).resolve().parents[1]


def test_postgresql_source_disjoint_seed_has_provenance_and_valid_graphs():
    episodes = load_jsonl(ROOT / "data/v4_postgresql_source_disjoint_test.jsonl")
    assert len(episodes) == 5
    assert {episode["split"] for episode in episodes} == {"test"}
    assert {episode["source_group"] for episode in episodes} == {
        "postgresql-16-to-17-release-history"
    }
    assert all(episode["annotation_status"] == "ai_assisted_provisional" for episode in episodes)
    assert all(episode["source"]["url"] == "https://www.postgresql.org/docs/17/release-17.html" for episode in episodes)
    assert all(episode.get("source_history") for episode in episodes)
    assert all(
        episode["source_history"][0]["url"] == "https://www.postgresql.org/docs/16/runtime-config-resource.html"
        if episode["id"] == "postgres17-old-snapshot-threshold-removal-001"
        else episode["source_history"][0]["url"] == "https://www.postgresql.org/docs/16/release-16.html"
        for episode in episodes
    )

    validate_dataset(episodes)

    # Diagnostic only: retain predictions for inspection without tuning against
    # these provisional labels or turning this test partition into development data.
    for episode in episodes:
        result = reconcile_claims(episode["previous"], episode["current"], threshold=0.48)
        assert isinstance(result["transitions"], list)
