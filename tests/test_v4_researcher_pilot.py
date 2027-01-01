from pathlib import Path

from axiom.v4_dataset import build_manifest, load_jsonl, validate_examples


def test_researcher_pilot_is_structurally_valid_and_not_misrepresented():
    path = Path(__file__).parents[1] / "data" / "v4_researcher_pilot.jsonl"
    rows = load_jsonl(path)
    summary = validate_examples(rows)

    assert len(rows) == 20
    assert summary["split_counts"] == {"development": 20}
    assert set(summary["annotation_status_counts"]) == {"researcher_labelled"}
    assert summary["independent_annotation_verified"] is False
    assert summary["semantic_correctness_verified"] is False
    assert {
        "UNCHANGED", "PARAPHRASE", "REFINEMENT", "QUALIFICATION",
        "FACTUAL_MODIFICATION", "POLARITY_OR_MODALITY_CHANGE",
        "CONTRADICTION", "SUPERSESSION", "SPLIT", "MERGE",
        "WITHDRAWAL", "NEW", "INCONCLUSIVE",
    } <= set(summary["relation_edge_counts"])


def test_researcher_pilot_manifest_is_reproducible():
    path = Path(__file__).parents[1] / "data" / "v4_researcher_pilot.jsonl"
    first = build_manifest(path)
    second = build_manifest(path)

    assert first == second
    assert first["episodes"] == 20
    assert len(first["sha256"]) == 64



def test_v4_dataset_validate_cli_writes_manifest(tmp_path, monkeypatch, capsys):
    import json
    import sys

    from axiom import cli

    source = Path(__file__).parents[1] / "data" / "v4_researcher_pilot.jsonl"
    manifest_path = tmp_path / "pilot-manifest.json"
    monkeypatch.setattr(cli, "AXIOM", lambda _db: object())
    monkeypatch.setattr(cli, "AXIOMV2", lambda _db: object())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "axiom",
            "v4-dataset-validate",
            "--input",
            str(source),
            "--manifest-output",
            str(manifest_path),
        ],
    )

    cli.main()

    printed = json.loads(capsys.readouterr().out)
    saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert printed["episodes"] == 20
    assert printed["manifest_output"] == str(manifest_path)
    assert saved["sha256"] == printed["sha256"]
