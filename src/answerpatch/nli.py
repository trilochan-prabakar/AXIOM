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
        self.calibrator = TemperatureCalibrator(temperature)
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
        raw = self._load()(sequences=evidence, candidate_labels=list(LABELS), hypothesis_template="This evidence {} the claim: " + claim)
        scores = dict(zip(raw["labels"], raw["scores"]))
        calibrated = self.calibrator.calibrate(scores)
        predicted = max(calibrated, key=calibrated.get)
        return NLIResult(**calibrated, predicted=predicted, method=f"transformers:{self.model_name}", calibrated=self.calibrator.temperature != 1.0)

def lexical_baseline(claim: str, evidence: str) -> NLIResult:
    """Explicit lexical similarity baseline; it does not infer entailment or contradiction."""
    from .text import overlap_score
    score = max(0.0, min(1.0, overlap_score(claim, evidence)))
    return NLIResult(entailment=score, contradiction=0.0, neutral=1.0-score,
                     predicted="entailment" if score >= 0.8 else "neutral",
                     method="lexical_overlap_baseline_NOT_NLI", calibrated=False)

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
