from __future__ import annotations

import math
from collections import Counter

from app.domain import Chunk, Hit
from app.embeddings import cosine
from app.text import tokens

K1, B = (1.5, 0.75)
RRF_K = 60


def bm25_scores(query: list[str], documents: list[list[str]]) -> list[float]:
    """Compute Okapi BM25 relevance scores for tokenized documents."""
    n_docs = len(documents)
    if not query or n_docs == 0:
        return [0.0] * n_docs

    avgdl = sum(len(doc) for doc in documents) / n_docs
    if avgdl == 0.0:
        return [0.0] * n_docs

    unique_terms = set(query)
    doc_freqs = {
        term: sum(1 for doc in documents if term in doc)
        for term in unique_terms
    }

    scores: list[float] = []
    for doc in documents:
        dl = len(doc)
        if dl == 0:
            scores.append(0.0)
            continue
        counts = Counter(doc)
        score = 0.0
        norm_factor = K1 * (1.0 - B + B * (dl / avgdl))
        for term in query:
            tf = counts.get(term, 0)
            if tf == 0:
                continue
            df = doc_freqs[term]
            idf = math.log(((n_docs - df + 0.5) / (df + 0.5)) + 1.0)
            score += idf * ((tf * (K1 + 1.0)) / (tf + norm_factor))
        scores.append(score)
    return scores


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = RRF_K) -> dict[int, float]:
    """Join ranked lists using positions only, so score scales do not matter."""
    fused: dict[int, float] = {}
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            fused[item] = fused.get(item, 0.0) + 1.0 / (k + position)
    return fused


def search(
    question: str,
    query_vector: list[float],
    chunks: list[Chunk],
    min_similarity: float,
    limit: int = 3,
) -> list[Hit]:
    """Return the best relevant chunks, or an empty list ('we do not know')."""
    query = tokens(question)
    if not query or not chunks:
        return []

    documents = [tokens(f"{c.doc_title} {c.section} {c.text}") for c in chunks]
    keyword = bm25_scores(query, documents)
    similar = [cosine(query_vector, c.embedding) for c in chunks]
    order = range(len(chunks))

    fused = reciprocal_rank_fusion(
        [
            sorted((i for i in order if keyword[i] > 0), key=lambda i: -keyword[i]),
            sorted(order, key=lambda i: -similar[i])[:20],
        ]
    )

    # Relevance gate: require at least `needed` distinct query words (up to 2)
    # to appear in the chunk, OR vector cosine similarity >= `min_similarity`.
    # Unrelated questions fail both checks and return [] instead of forcing
    # weak matches into the LLM prompt.
    needed = min(2, len(set(query)))
    hits: list[Hit] = []
    for index in sorted(fused, key=lambda i: (-fused[i], i)):
        overlap = len(set(query) & set(documents[index]))
        if overlap >= needed or similar[index] >= min_similarity:
            hits.append(Hit(chunks[index], fused[index], overlap, similar[index]))
        if len(hits) == limit:
            break
    return hits
