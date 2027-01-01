import json
import sys

from axiom.cli import main


def test_v4_reconcile_cli_reads_json_and_emits_decision(tmp_path, monkeypatch, capsys):
    payload = {
        "previous": ["The service supports 12 users."],
        "current": ["The service supports 20 users."],
    }
    input_path = tmp_path / "claims.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "axiom", "--db", str(tmp_path / "cli.db"),
        "v4-reconcile", "--input", str(input_path),
    ])

    main()

    output = json.loads(capsys.readouterr().out)
    assert output["algorithm"] == "axiom-v4-qualifier-sensitive-heuristic-0.2"
    assert output["transitions"][0]["relation"] == "FACTUAL_MODIFICATION"


def test_v4_reconcile_cli_rejects_invalid_input_shape(tmp_path, monkeypatch):
    import pytest

    input_path = tmp_path / "invalid.json"
    input_path.write_text(json.dumps({"claims": []}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "axiom", "--db", str(tmp_path / "cli.db"),
        "v4-reconcile", "--input", str(input_path),
    ])

    with pytest.raises(ValueError, match="previous and current arrays"):
        main()
