"""Optional NLI validation and temperature calibration for V2.

No model is downloaded implicitly. Configure ANSWERPATCH_NLI_MODEL to enable
the Hugging Face zero-shot sequence-classification pipeline. Without it, callers
must explicitly select the lexical baseline; lexical scores are not entailment.
"""
from __future__ import annotations
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

LABELS = ("entailment", "contradiction", "neutral")

@dataclass(frozen=True)
class NLIResult:
    entailment: float
    contradiction: float
    neutral: float
    predicted: str
    method: str
    calibrated: bool
    relevance: float = 0.0

class TemperatureCalibrator:
    def __init__(self, temperature: float = 1.0):
        if not math.isfinite(temperature) or temperature <= 0:
            raise ValueError("temperature must be a finite positive number")
        self.temperature = float(temperature)

    def calibrate(self, probabilities: dict[str, float]) -> dict[str, float]:
        values = [max(1e-9, min(1.0, float(probabilities.get(k, 0.0)))) for k in LABELS]
        logits = [math.log(v) / self.temperature for v in values]
        peak = max(logits)
        exps = [math.exp(v - peak) for v in logits]
        total = sum(exps)
        return {label: exps[i] / total for i, label in enumerate(LABELS)}

    @classmethod
    def from_file(cls, path: str | Path) -> "TemperatureCalibrator":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["temperature"])

class NLIValidator:
    def __init__(self, model_name: str | None = None, temperature: float = 1.0):
        self.model_name = model_name or os.getenv("ANSWERPATCH_NLI_MODEL")
        calibration_path = os.getenv("ANSWERPATCH_NLI_CALIBRATION")
        if calibration_path:
            self.calibrator = TemperatureCalibrator.from_file(calibration_path)
            self.is_calibrated = True
        else:
            configured_temperature = float(os.getenv("ANSWERPATCH_NLI_TEMPERATURE", temperature))
            self.calibrator = TemperatureCalibrator(configured_temperature)
            self.is_calibrated = os.getenv("ANSWERPATCH_NLI_CALIBRATED", "false").lower() == "true"
        self._pipeline = None

    @property
    def available(self) -> bool:
        return bool(self.model_name)

    def _load(self):
        if self._pipeline is None:
            if not self.model_name:
                raise RuntimeError("NLI model not configured; set ANSWERPATCH_NLI_MODEL")
            try:
                from transformers import pipeline
            except ImportError as exc:
                raise RuntimeError("Install the optional 'nli' dependencies to use NLI") from exc
            self._pipeline = pipeline("zero-shot-classification", model=self.model_name)
        return self._pipeline

    def validate(self, claim: str, evidence: str) -> NLIResult:
        if not claim.strip() or not evidence.strip():
            raise ValueError("claim and evidence must be non-empty")
        candidate_map = {
            "supports": "entailment",
            "contradicts": "contradiction",
            "is neutral with respect to": "neutral",
            "entailment": "entailment",
            "contradiction": "contradiction",
            "neutral": "neutral",
        }
        raw = self._load()(
            sequences=evidence,
            candidate_labels=["supports", "contradicts", "is neutral with respect to"],
            hypothesis_template="This evidence {} the following claim: " + claim,
        )
        scores = {candidate_map[label]: score for label, score in zip(raw["labels"], raw["scores"])}
        calibrated = self.calibrator.calibrate(scores)
        predicted = max(calibrated, key=calibrated.get)
        return NLIResult(**calibrated, predicted=predicted, method=f"transformers:{self.model_name}", calibrated=self.is_calibrated)

def lexical_baseline(claim: str, evidence: str) -> NLIResult:
    """Explicit lexical similarity baseline; it does not infer entailment or contradiction."""
    from .text import overlap_score
    score = max(0.0, min(1.0, overlap_score(claim, evidence)))
    return NLIResult(entailment=0.0, contradiction=0.0, neutral=1.0,
                     predicted="neutral", method="lexical_overlap_baseline_NOT_NLI",
                     calibrated=False, relevance=score)


def fit_temperature(probability_rows: list[dict[str, float]], true_labels: list[str],
                   candidates: list[float] | None = None) -> dict:
    """Fit scalar temperature by held-out negative log likelihood grid search."""
    if len(probability_rows) != len(true_labels) or not true_labels:
        raise ValueError("non-empty probability rows and matching labels are required")
    if any(label not in LABELS for label in true_labels):
        raise ValueError(f"labels must be one of {LABELS}")
    grid = candidates or [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
    if any(not math.isfinite(t) or t <= 0 for t in grid):
        raise ValueError("candidate temperatures must be finite and positive")
    scored=[]
    for temperature in grid:
        calibrator=TemperatureCalibrator(temperature)
        loss=0.0
        for probabilities,label in zip(probability_rows,true_labels):
            calibrated=calibrator.calibrate(probabilities)
            loss -= math.log(max(1e-12,calibrated[label]))
        scored.append((loss/len(true_labels),float(temperature)))
    loss,temperature=min(scored)
    return {"temperature":temperature,"negative_log_likelihood":loss,
            "samples":len(true_labels),"method":"grid_search_temperature_scaling"}

def expected_calibration_error(confidences: list[float], correct: list[bool], bins: int = 10) -> float:
    if len(confidences) != len(correct) or not confidences or bins < 1:
        raise ValueError("equal non-empty confidence/label arrays and bins >= 1 required")
    if any(not 0 <= c <= 1 for c in confidences):
        raise ValueError("confidences must be in [0,1]")
    error = 0.0
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        indices = [j for j, c in enumerate(confidences) if lo <= c < hi or (i == bins - 1 and c == 1)]
        if indices:
            avg_conf = sum(confidences[j] for j in indices) / len(indices)
            accuracy = sum(correct[j] for j in indices) / len(indices)
            error += len(indices) / len(confidences) * abs(avg_conf - accuracy)
    return error

def fit_calibration_file(input_path: str | Path, output_path: str | Path) -> dict:
    """Fit temperature from JSON {probabilities: [...], labels: [...]} and write calibration metadata."""
    source = json.loads(Path(input_path).read_text(encoding="utf-8"))
    report = fit_temperature(source["probabilities"], source["labels"])
    Path(output_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
