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
    start_offset: int = -1
    end_offset: int = -1

def extract_atomic_claims(text: str) -> list[AtomicClaim]:
    """Split answer text into factual clauses while retaining exact character spans."""
    output: list[AtomicClaim] = []
    cursor = 0
    pattern = re.compile(
        r";\s*|\s+(?:but|whereas|while)\s+|"
        r"\s+and\s+(?=[A-Za-z][A-Za-z'-]*\s+(?:is|are|was|were|has|have|had|can|must|will|does|do|did)\b)",
        flags=re.I,
    )
    for sentence in split_sentences(text):
        sentence_start = text.find(sentence, cursor)
        if sentence_start < 0:
            continue
        cursor = sentence_start + len(sentence)
        boundaries = [match for match in pattern.finditer(sentence)]
        segment_start = 0
        segments = []
        for match in boundaries:
            segments.append((segment_start, match.start()))
            segment_start = match.end()
        segments.append((segment_start, len(sentence)))
        for start, end in segments:
            raw = sentence[start:end]
            left = len(raw) - len(raw.lstrip(" ,"))
            right = len(raw.rstrip(" ,"))
            value = raw.strip(" ,")
            if not value:
                continue
            absolute_start = sentence_start + start + left
            absolute_end = sentence_start + start + right
            output.append(AtomicClaim(value, len(output), absolute_start, absolute_end))
    return output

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
