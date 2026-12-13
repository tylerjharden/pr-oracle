from __future__ import annotations

import math
import re
from collections import Counter

_TOKEN = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def bm25_top(
    query: str,
    documents: list[tuple[str, str]],
    k: int,
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[str]:
    if k <= 0 or not documents:
        return []
    query_terms = tokenize(query)
    if not query_terms:
        return []
    parsed = [(doc_id, tokenize(text)) for doc_id, text in documents]
    doc_count = len(parsed)
    avg_len = sum(len(tokens) for _, tokens in parsed) / doc_count
    if avg_len == 0:
        return []
    document_frequency: Counter[str] = Counter()
    for _, tokens in parsed:
        document_frequency.update(set(tokens))
    scored: list[tuple[float, str]] = []
    for doc_id, tokens in parsed:
        if not tokens:
            continue
        counts = Counter(tokens)
        length = len(tokens)
        score = 0.0
        for term in query_terms:
            frequency = counts.get(term, 0)
            if frequency == 0:
                continue
            df = document_frequency[term]
            idf = math.log(1 + (doc_count - df + 0.5) / (df + 0.5))
            denom = frequency + k1 * (1 - b + b * length / avg_len)
            score += idf * (frequency * (k1 + 1)) / denom
        if score > 0:
            scored.append((score, doc_id))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [doc_id for _, doc_id in scored[:k]]
