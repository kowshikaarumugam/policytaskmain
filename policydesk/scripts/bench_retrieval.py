from __future__ import annotations

import time

from app.domain import Chunk
from app.embeddings import OfflineEmbedder
from app.evaluation import percentile
from app.retrieval import search


def build_synthetic_chunks(count: int, embedder: OfflineEmbedder) -> list[Chunk]:
    topics = [
        ("Leave Policy", "Annual leave", "Employees get 24 paid annual leave days and 10 sick leave days."),
        ("On-Call Playbook", "Rotation", "Engineers rotate on-call weekly and receive a day off in lieu."),
        ("Remote Work Policy", "Equipment", "New hires receive a 500 USD stipend for ergonomic home equipment."),
        ("Code of Conduct", "Gifts", "Gifts worth over 50 USD must be reported to your manager."),
    ]
    sample_texts = [f"{t}. {s}. {body} clause {i}" for i in range(count) for t, s, body in [topics[i % len(topics)]]]
    vectors = embedder.embed(sample_texts, "document")
    return [
        Chunk(
            id=i + 1,
            tenant_id="acme",
            document_id=f"doc-{i % len(topics)}",
            title=topics[i % len(topics)][0],
            department="general",
            section=topics[i % len(topics)][1],
            text=f"{topics[i % len(topics)][2]} clause {i}",
            embedding=tuple(vectors[i]),
        )
        for i in range(count)
    ]


def main() -> None:
    embedder = OfflineEmbedder()
    question = "How many paid annual leave days do employees get?"
    query_vector = embedder.embed([question], "query")[0]

    print(f"{'chunks':>7}  {'search ms (p50)':>15}  {'p95 ms':>8}")
    for size in (100, 1000, 10000):
        chunks = build_synthetic_chunks(size, embedder)
        timings_ms: list[float] = []
        runs = 15 if size <= 1000 else 5
        for _ in range(runs):
            t0 = time.perf_counter()
            search(question, query_vector, chunks, min_similarity=0.25, limit=3)
            timings_ms.append((time.perf_counter() - t0) * 1000.0)
        p50 = percentile(timings_ms, 50)
        p95 = percentile(timings_ms, 95)
        print(f"{size:>7}  {p50:>15.2f}  {p95:>8.2f}")

    print("Note: Full-scan latency scales linearly; switch to pgvector/vector index before 5,000 chunks.")


if __name__ == "__main__":
    main()
