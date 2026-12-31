from pathlib import Path

from scripts.evaluate_v3_cases import run_evaluation


def test_labelled_source_evolution_evaluation_matches_expected_baselines():
    dataset = Path(__file__).resolve().parents[1] / "examples" / "v3_source_evolution_cases.json"
    result = run_evaluation(dataset)
    assert result["dataset"]["cases"] == 8
    assert result["selective_metrics"]["accuracy"] == 1.0
    assert result["full_revalidation_metrics"]["accuracy"] == 1.0
    assert result["efficiency"]["selective_checks"] == 7
    assert result["efficiency"]["checks_avoided"] == 1
