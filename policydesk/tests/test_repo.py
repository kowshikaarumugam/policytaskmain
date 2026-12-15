import tempfile
import unittest
from pathlib import Path

from app.db import Database
from app.domain import User
from app.repo import (
    add_audit,
    add_chunk,
    add_document,
    add_tenant,
    add_user,
    corpus_version,
    get_login_row,
    get_user,
    list_documents,
    readable_chunks,
    set_login_state,
    verify_audit_chain,
)


class RepoAndDatabaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "policydesk_test.db")
        self.db = Database(self.db_path)

    def tearDown(self) -> None:
        self.db.close()
        self._tmp.cleanup()

    def _seed_two_tenants(self) -> tuple[User, User, User]:
        self.db.migrate()
        asha = User(
            id="u-asha",
            tenant_id="acme",
            email="Asha@Acme.test",
            name="Asha",
            role="employee",
            department="engineering",
        )
        ravi = User(
            id="u-ravi",
            tenant_id="acme",
            email="ravi@acme.test",
            name="Ravi",
            role="admin",
            department="hr",
        )
        other = User(
            id="u-globex",
            tenant_id="globex",
            email="mia@globex.test",
            name="Mia",
            role="admin",
            department="hr",
        )

        with self.db.session(write=True) as conn:
            add_tenant(conn, "acme", "Acme Corp")
            add_tenant(conn, "globex", "Globex Inc")
            add_user(conn, asha, "hash-asha")
            add_user(conn, ravi, "hash-ravi")
            add_user(conn, other, "hash-mia")

            add_document(conn, "acme", "doc-leave", "Annual Leave Policy", "general", 1, "h1", 100.0)
            add_document(conn, "acme", "doc-eng", "On-Call Playbook", "engineering", 1, "h2", 101.0)
            add_document(conn, "acme", "doc-hr", "Executive Comp", "hr", 1, "h3", 102.0)
            add_document(conn, "globex", "doc-leave", "Globex Leave", "general", 1, "h4", 103.0)

            add_chunk(conn, "acme", "doc-leave", "Annual", "Employees get 20 leave days.", "offline", [0.1, 0.2])
            add_chunk(conn, "acme", "doc-eng", "Rotation", "Engineering on-call handoff.", "offline", [0.3, 0.4])
            add_chunk(conn, "acme", "doc-hr", "Bands", "HR salary bands.", "offline", [0.5, 0.6])
            add_chunk(conn, "acme", "doc-eng", "Extra", "Other embed model chunk.", "gemini-embedding-2", [0.9, 0.1])
            add_chunk(conn, "globex", "doc-leave", "Annual", "Globex leave days.", "offline", [0.7, 0.8])

        return asha, ravi, other

    def test_migrations_are_idempotent_and_session_rolls_back(self) -> None:
        first_run = self.db.migrate()
        second_run = self.db.migrate()
        self.assertEqual(first_run, ["001_init.sql"])
        self.assertEqual(second_run, [])

        with self.assertRaises(RuntimeError):
            with self.db.session(write=True) as conn:
                add_tenant(conn, "temp", "Temp Tenant")
                raise RuntimeError("boom")

        with self.db.session() as conn:
            row = conn.execute("SELECT id FROM tenants WHERE id = ?", ("temp",)).fetchone()
            self.assertIsNone(row)

    def test_tenant_and_department_isolation_in_list_documents(self) -> None:
        asha, ravi, other = self._seed_two_tenants()

        with self.db.session() as conn:
            asha_docs = [row["id"] for row in list_documents(conn, asha)]
            ravi_docs = [row["id"] for row in list_documents(conn, ravi)]
            globex_docs = [(row["tenant_id"], row["title"]) for row in list_documents(conn, other)]

        self.assertEqual(asha_docs, ["doc-eng", "doc-leave"])
        self.assertEqual(ravi_docs, ["doc-eng", "doc-hr", "doc-leave"])
        self.assertEqual(globex_docs, [("globex", "Globex Leave")])

    def test_readable_chunks_and_corpus_version_filter_by_tenant_and_model(self) -> None:
        asha, ravi, _ = self._seed_two_tenants()

        with self.db.session() as conn:
            asha_chunks = readable_chunks(conn, asha, "offline")
            ravi_chunks = readable_chunks(conn, ravi, "offline")
            v_acme_before = corpus_version(conn, "acme")
            v_globex_before = corpus_version(conn, "globex")

        self.assertEqual([c.document_id for c in asha_chunks], ["doc-eng", "doc-leave"])
        self.assertTrue(all(c.tenant_id == "acme" for c in asha_chunks))
        self.assertEqual([c.document_id for c in ravi_chunks], ["doc-eng", "doc-hr", "doc-leave"])

        with self.db.session(write=True) as conn:
            add_document(conn, "acme", "doc-new", "Security Policy", "general", 1, "h5", 200.0)
            v_acme_after = corpus_version(conn, "acme")
            v_globex_after = corpus_version(conn, "globex")

        self.assertNotEqual(v_acme_before, v_acme_after)
        self.assertEqual(v_globex_before, v_globex_after)

    def test_user_lookup_and_login_lockout_state(self) -> None:
        asha, _, _ = self._seed_two_tenants()

        with self.db.session() as conn:
            fetched = get_user(conn, asha.id)
            login = get_login_row(conn, "ASHA@ACME.TEST")
            missing = get_user(conn, "no-such-user")

        self.assertIsNotNone(fetched)
        assert fetched is not None
        self.assertEqual(fetched.id, asha.id)
        self.assertEqual(fetched.tenant_id, asha.tenant_id)
        self.assertEqual(fetched.email, "asha@acme.test")
        self.assertEqual(fetched.department, "engineering")
        self.assertIsNone(missing)
        self.assertIsNotNone(login)
        assert login is not None
        login_user, login_row = login
        self.assertEqual(login_user.id, "u-asha")
        self.assertEqual(login_row["password_hash"], "hash-asha")
        self.assertEqual(login_row["failed_attempts"], 0)

        with self.db.session(write=True) as conn:
            set_login_state(conn, asha.id, failed=5, locked_until=12345.5)

        with self.db.session() as conn:
            updated = get_login_row(conn, "asha@acme.test")
        assert updated is not None
        self.assertEqual(updated[1]["failed_attempts"], 5)
        self.assertAlmostEqual(updated[1]["locked_until"], 12345.5)

    def test_audit_hash_chain_verifies_and_detects_tampering(self) -> None:
        asha, ravi, _ = self._seed_two_tenants()

        with self.db.session(write=True) as conn:
            add_audit(conn, "acme", asha.id, "ask", "Annual leave question", 1000.0)
            add_audit(conn, "acme", ravi.id, "approve", "Approved TCK-001", 1005.0)
            add_audit(conn, "globex", "u-globex", "login", "Signed in", 1010.0)
            self.assertTrue(verify_audit_chain(conn))

        # Tamper directly with row 2 in SQLite to simulate unauthorized edit
        with self.db.session(write=True) as conn:
            conn.execute(
                "UPDATE audit_log SET detail = ? WHERE seq = ?",
                ("Tampered detail", 2),
            )
            self.assertFalse(verify_audit_chain(conn))


if __name__ == "__main__":
    unittest.main(verbosity=2)
