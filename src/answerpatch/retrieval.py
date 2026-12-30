"""Transparent lexical retrieval baseline for V1.

This module intentionally avoids pretending that token overlap is semantic search.
It returns ranked source chunks with inspectable scores and stable provenance.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from .text import tokens


def rank_chunks(query: str, chunks: list[dict], limit: int = 5) -> list[dict]:
    query_terms = tokens(query)
    if not query_terms or limit <= 0:
        return []
    documents = [tokens(str(chunk.get("content", ""))) for chunk in chunks]
    df = Counter(term for terms in documents for term in query_terms if term in terms)
    total = max(len(documents), 1)
    ranked = []
    for chunk, terms in zip(chunks, documents):
        if not terms:
            continue
        frequencies = Counter(re.findall(r"[a-z0-9]+", str(chunk.get("content", "")).lower()))
        score = 0.0
        for term in query_terms:
            if term in terms:
                idf = math.log(1.0 + (total - df[term] + 0.5) / (df[term] + 0.5))
                tf = frequencies[term]
                score += idf * (tf * 2.2) / (tf + 1.2)
        if score > 0:
            ranked.append({**chunk, "score": round(score, 6)})
    return sorted(ranked, key=lambda item: (-item["score"], item.get("id", 0)))[:limit]
