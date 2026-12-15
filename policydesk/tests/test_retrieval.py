import unittest

from app.domain import Chunk
from app.embeddings import OfflineEmbedder
from app.evaluation import (
    mean_reciprocal_rank,
    percentile,
    precision_recall_f1,
    recall_at_k,
)
from app.retrieval import bm25_scores, reciprocal_rank_fusion, search


def _make_chunks(embedder: OfflineEmbedder) -> list[Chunk]:
    raw_docs = [
        (
            1,
            "leave-policy",
            "Leave Policy",
            "general",
            "Annual leave",
            "Every full-time employee receives 24 days of paid annual leave per calendar year.",
        ),
        (
            2,
            "leave-policy",
            "Leave Policy",
            "general",
            "Sick leave",
            "Employees receive 10 days of paid sick leave. A doctor's note is required after 3 days.",
        ),
        (
            3,
            "oncall-playbook",
            "On-Call Playbook",
            "engineering",
            "Rotation schedule",
            "Engineers receive one day off in lieu after completing a weekend incident shift.",
        ),
        (
            4,
            "remote-work-policy",
            "Remote Work Policy",
            "general",
            "Home office equipment",
            "New hires receive a one-time 500 USD stipend for an ergonomic chair, monitor, or keyboard.",
        ),
        (
            5,
            "code-of-conduct",
            "Code of Conduct",
            "general",
            "Gifts",
            "Gifts worth more than 50 USD must be reported under code POL-50G.",
        ),
    ]
    vectors = embedder.embed(
        [f"{title}. {section}. {text}" for _, _, title, _, section, text in raw_docs],
        "document",
    )
    return [
        Chunk(
            id=cid,
            tenant_id="acme",
            document_id=doc_id,
            title=title,
            department=dept,
            section=section,
            text=text,
            embedding=tuple(vec),
        )
        for (cid, doc_id, title, dept, section, text), vec in zip(raw_docs, vectors, strict=True)
    ]


class RetrievalAndEvaluationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.embedder = OfflineEmbedder()
        self.chunks = _make_chunks(self.embedder)

    def test_bm25_scores_ranks_exact_code_and_terms_highest(self) -> None:
        docs = [
            ["annual", "leave", "days"],
            ["gifts", "reported", "pol", "50g"],
            ["remote", "work", "ergonomic", "stipend"],
        ]
        scores = bm25_scores(["pol", "50g"], docs)
        self.assertGreater(scores[1], scores[0])
        self.assertGreater(scores[1], scores[2])
        self.assertEqual(scores[0], 0.0)

    def test_reciprocal_rank_fusion_merges_rankings(self) -> None:
        fused = reciprocal_rank_fusion([[2, 0, 1], [0, 2]])
        # Item 0 is rank 2 + rank 1; item 2 is rank 1 + rank 2 -> tied and both > item 1.
        self.assertAlmostEqual(fused[0], fused[2])
        self.assertGreater(fused[0], fused[1])

    def test_hybrid_search_finds_policy_and_three_custom_questions(self) -> None:
        cases = [
            ("How many days of annual leave do I get?", "leave-policy"),
            # Three custom questions covering seeded Acme policies:
            ("What is the stipend for a home office ergonomic chair?", "remote-work-policy"),
            ("Do engineers get a day off in lieu for weekend incident shifts?", "oncall-playbook"),
            ("When is a doctor's note needed for sick leave?", "leave-policy"),
        ]
        expected_docs: list[str] = []
        ranked_docs: list[list[str]] = []
        for question, expected_doc in cases:
            qvec = self.embedder.embed([question], "query")[0]
            hits = search(question, qvec, self.chunks, min_similarity=0.30, limit=3)
            self.assertTrue(hits, f"Expected hits for: {question}")
            self.assertEqual(hits[0].chunk.document_id, expected_doc)
            expected_docs.append(expected_doc)
            ranked_docs.append([h.chunk.document_id for h in hits])

        self.assertEqual(recall_at_k(expected_docs, ranked_docs, k=3), 1.0)
        self.assertEqual(mean_reciprocal_rank(expected_docs, ranked_docs), 1.0)

    def test_unrelated_questions_find_nothing(self) -> None:
        for question in (
            "What is the best recipe for chocolate cake?",
            "Who won the Premier League football trophy?",
        ):
            qvec = self.embedder.embed([question], "query")[0]
            hits = search(question, qvec, self.chunks, min_similarity=0.35, limit=3)
            self.assertEqual(hits, [])

    def test_evaluation_recall_mrr_and_f1(self) -> None:
        expected = ["doc-a", "doc-b", "doc-c"]
        results = [["doc-a", "doc-x"], ["doc-x", "doc-b"], ["doc-y", "doc-z"]]
        self.assertAlmostEqual(recall_at_k(expected, results, k=2), 2.0 / 3.0)
        self.assertAlmostEqual(mean_reciprocal_rank(expected, results), 0.5)

        truth = ["not_found", "answered", "not_found", "answered"]
        guess = ["not_found", "not_found", "not_found", "answered"]
        precision, recall, f1 = precision_recall_f1(truth, guess, "not_found")
        self.assertAlmostEqual(precision, 2.0 / 3.0)
        self.assertAlmostEqual(recall, 1.0)
        self.assertAlmostEqual(f1, 0.8)

    def test_percentile_handles_interpolation_and_empty(self) -> None:
        self.assertEqual(percentile([], 95), 0.0)
        self.assertAlmostEqual(percentile([10.0, 20.0, 30.0, 40.0], 50), 25.0)
        self.assertAlmostEqual(percentile([10.0, 20.0, 30.0, 40.0], 95), 38.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
