import json
import pytest

from answerpatch.evaluation import binary_metrics, run_reference_benchmark, write_report


def test_binary_metrics():
    result = binary_metrics([True, False, True, False], [True, False, False, True])
    assert result["true_positive"] == 1
    assert result["false_positive"] == 1
    assert result["false_negative"] == 1
    assert result["true_negative"] == 1
    assert result["f1"] == 0.5


def test_reference_benchmark_detects_changed_claim_and_preserves_unaffected(tmp_path):
    result = run_reference_benchmark()
    assert result["metrics"]["precision"] == 1.0
    assert result["metrics"]["recall"] == 1.0
    assert result["metrics"]["unaffected_claim_preservation"] == 1.0
    assert result["note"].startswith("One hand-authored scenario")


def test_evaluation_report_is_written(tmp_path):
    path = tmp_path / "evaluation.json"
    result = write_report(path)
    assert json.loads(path.read_text(encoding="utf-8"))["benchmark"] == result["benchmark"]


def test_binary_metrics_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        binary_metrics([], [])
