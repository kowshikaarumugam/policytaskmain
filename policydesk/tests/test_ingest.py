import tempfile
import unittest
from pathlib import Path

from app import repo
from app.chunking import chunk_document, split_sections, split_words
from app.db import Database
from app.domain import Invalid
from app.embeddings import OfflineEmbedder
from app.ingest import ingest_document, parse_front_matter


class CountingEmbedder(OfflineEmbedder):
    def __init__(self, fail: bool = False) -> None:
        super().__init__()
        self.calls: list[tuple[list[str], str]] = []
        self.fail = fail

    def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        self.calls.append((list(texts), kind))
        if self.fail:
            raise RuntimeError("embedding service unavailable")
        return super().embed(texts, kind)


class IngestAndChunkingTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "ingest_test.db")
        self.db = Database(self.db_path)
        self.db.migrate()
        with self.db.session(write=True) as conn:
            repo.add_tenant(conn, "acme", "Acme Corp")

    def tearDown(self) -> None:
        self.db.close()
        self._tmp.cleanup()

    def test_split_words_overlap_and_validation(self) -> None:
        words = " ".join(f"w{i}" for i in range(15))
        pieces = split_words(words, max_words=6, overlap=2)
        self.assertEqual(len(pieces), 4)
        self.assertEqual(pieces[0].split()[-2:], pieces[1].split()[:2])

        with self.assertRaises(ValueError):
            split_words("hello world", max_words=5, overlap=5)

    def test_chunk_document_cuts_at_headings_and_windows(self) -> None:
        md = (
            "# Annual Leave\n"
            + " ".join(f"leave{i}" for i in range(150))
            + "\n\n## Sick Leave\nEmployees get 10 days of paid sick leave."
        )
        sections = split_sections(md)
        self.assertEqual([title for title, _ in sections], ["Annual Leave", "Sick Leave"])

        chunks = chunk_document(md, max_words=120)
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[0][0], "Annual Leave")
        self.assertEqual(chunks[1][0], "Annual Leave")
        self.assertEqual(chunks[2][0], "Sick Leave")

    def test_parse_front_matter_extracts_metadata_and_body(self) -> None:
        raw = (
            "---\n"
            "id: remote-work\n"
            "title: \"Remote Work Policy\"\n"
            "department: general\n"
            "---\n\n"
            "# Schedule\nWork hybrid two days a week.\n"
        )
        meta, body = parse_front_matter(raw)
        self.assertEqual(meta["id"], "remote-work")
        self.assertEqual(meta["title"], "Remote Work Policy")
        self.assertEqual(meta["department"], "general")
        self.assertTrue(body.startswith("# Schedule"))

        plain_meta, plain_body = parse_front_matter("# Only heading\nBody text.")
        self.assertEqual(plain_meta, {})
        self.assertEqual(plain_body, "# Only heading\nBody text.")

    def test_saving_twice_changes_nothing(self) -> None:
        embedder = CountingEmbedder()
        body = "# Annual leave\nEmployees get 24 paid annual leave days."

        first = ingest_document(
            self.db, embedder, "acme", "u-ravi", "leave-policy", "Leave Policy", "general", body, 100.0
        )
        second = ingest_document(
            self.db, embedder, "acme", "u-ravi", "leave-policy", "Leave Policy", "general", body, 200.0
        )

        self.assertEqual(first, "created")
        self.assertEqual(second, "unchanged")
        self.assertEqual(len(embedder.calls), 1)

        with self.db.session() as conn:
            doc = conn.execute(
                "SELECT version FROM documents WHERE tenant_id = ? AND id = ?",
                ("acme", "leave-policy"),
            ).fetchone()
            audits = conn.execute(
                "SELECT action, detail FROM audit_log WHERE tenant_id = ?",
                ("acme",),
            ).fetchall()
            self.assertEqual(doc["version"], 1)
            self.assertEqual(len(audits), 1)
            self.assertTrue(repo.verify_audit_chain(conn))

    def test_updating_document_bumps_version_replaces_chunks_and_audits(self) -> None:
        embedder = CountingEmbedder()
        first = ingest_document(
            self.db,
            embedder,
            "acme",
            "u-ravi",
            "leave-policy",
            "Leave Policy",
            "general",
            "# Annual leave\nOld rule: 20 days.",
            100.0,
        )
        second = ingest_document(
            self.db,
            embedder,
            "acme",
            "u-ravi",
            "leave-policy",
            "Leave Policy",
            "general",
            "# Annual leave\nNew rule: 24 days.\n\n# Carry over\nUp to 5 days.",
            150.0,
        )

        self.assertEqual(first, "created")
        self.assertEqual(second, "updated")

        with self.db.session() as conn:
            doc = conn.execute(
                "SELECT version FROM documents WHERE tenant_id = ? AND id = ?",
                ("acme", "leave-policy"),
            ).fetchone()
            chunks = conn.execute(
                "SELECT section, text, embed_model FROM chunks WHERE tenant_id = ? AND doc_id = ? ORDER BY id",
                ("acme", "leave-policy"),
            ).fetchall()
            audits = conn.execute(
                "SELECT action, detail FROM audit_log WHERE tenant_id = ? ORDER BY seq",
                ("acme",),
            ).fetchall()
            self.assertEqual(doc["version"], 2)
            self.assertEqual([c["section"] for c in chunks], ["Annual leave", "Carry over"])
            self.assertTrue(all(c["embed_model"] == "offline" for c in chunks))
            self.assertEqual(len(audits), 2)
            self.assertTrue(repo.verify_audit_chain(conn))

    def test_invalid_inputs_and_embed_error_leaves_db_clean(self) -> None:
        embedder = CountingEmbedder()
        with self.assertRaises(Invalid):
            ingest_document(self.db, embedder, "acme", "u-1", "BAD ID!", "Title", "general", "Hello", 1.0)
        with self.assertRaises(Invalid):
            ingest_document(self.db, embedder, "acme", "u-1", "valid-id", "   ", "general", "Hello", 1.0)
        with self.assertRaises(Invalid):
            ingest_document(self.db, embedder, "acme", "u-1", "valid-id", "Title", "general", "   \n ", 1.0)

        failing_embedder = CountingEmbedder(fail=True)
        with self.assertRaises(RuntimeError):
            ingest_document(
                self.db,
                failing_embedder,
                "acme",
                "u-1",
                "policy-one",
                "Policy One",
                "general",
                "# Section\nSome real policy content.",
                10.0,
            )

        with self.db.session() as conn:
            count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
