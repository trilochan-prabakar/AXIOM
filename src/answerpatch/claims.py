"""V2 atomic claim decomposition and conservative lineage matching."""
from __future__ import annotations
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from .text import normalize, split_sentences, tokens

@dataclass(frozen=True)
class AtomicClaim:
    text: str
    ordinal: int

def extract_atomic_claims(text: str) -> list[AtomicClaim]:
    """Split sentence-level text into independently testable clauses.

    This deterministic extractor is intentionally transparent. It preserves
    conjunctions that do not introduce a second finite clause and never claims
    model-level semantic decomposition.
    """
    output: list[str] = []
    for sentence in split_sentences(text):
        clauses = re.split(r";\s*|\s+(?:but|whereas|while)\s+", sentence, flags=re.I)
        expanded: list[str] = []
        for clause in clauses:
            # Split coordinated clauses only when the right side has an explicit subject.
            parts = re.split(r"\s+and\s+(?=(?:the |a |an |[A-Z][a-z]+\s+)?(?:is|are|was|were|has|have|had|can|must|will|does|do|did)\b)", clause)
            expanded.extend(p.strip(" ,") for p in parts if p.strip(" ,"))
        output.extend(expanded)
    return [AtomicClaim(text=value, ordinal=i) for i, value in enumerate(output)]

def _similarity(a: str, b: str) -> float:
    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return 0.0
    seq = SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(tokens(na)), set(tokens(nb))
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    return 0.6 * seq + 0.4 * jac

def infer_lineage(previous: list[str], current: list[str], threshold: float = 0.55) -> list[dict]:
    """Return conservative SPLIT/MERGE/REPHRASE/REPLACES lineage candidates."""
    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")
    scores = [[_similarity(old, new) for new in current] for old in previous]
    relations: list[dict] = []
    for i, old in enumerate(previous):
        matches = [j for j, score in enumerate(scores[i]) if score >= threshold]
        if len(matches) > 1:
            for j in matches:
                relations.append({"source_index": i, "target_index": j, "relation": "SPLIT_FROM", "score": round(scores[i][j], 4)})
        elif len(matches) == 1:
            j = matches[0]
            reverse = [k for k in range(len(previous)) if scores[k][j] >= threshold]
            relation = "MERGED_FROM" if len(reverse) > 1 else ("SAME_FACT_REPHRASED" if normalize(old) != normalize(current[j]) else "SAME_CLAIM")
            relations.append({"source_index": i, "target_index": j, "relation": relation, "score": round(scores[i][j], 4)})
        else:
            relations.append({"source_index": i, "target_index": None, "relation": "REPLACES_OR_RETIRED", "score": max(scores[i], default=0.0)})
    return relations
