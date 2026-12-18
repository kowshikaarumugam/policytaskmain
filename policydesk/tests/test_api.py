from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app import repo
from app.auth import hash_password
from app.config import load_settings
from app.domain import Completion, User
from app.ingest import ingest_document
from app.main import SECURITY_HEADERS, create_app, discover_routes
from app.ratelimit import RateLimiter
from app.services import build_services
from app.web import Route, TestClient


class _FakeClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


class _StubModel:
    name = "stub-model"

    def __init__(self, reply: str = "Employees receive 20 days of annual leave [1].") -> None:
        self.reply = reply
        self.calls = 0

    def complete(self, system: str, user: str) -> Completion:
        _ = (system, user)
        self.calls += 1
        return Completion(text=self.reply, input_tokens=40, output_tokens=15, model=self.name)


class SecureWebApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self._tmp.name) / "api_test.db")
        self.wall_clock = _FakeClock(1_700_000_000.0)
        self.mono_clock = _FakeClock(1_000.0)
        self.model = _StubModel()
        self.settings = load_settings(
            {
                "ENV": "dev",
                "DATABASE_PATH": self.db_path,
                "RATE_LIMIT_PER_MINUTE": "3",
                "LOGIN_LIMIT_PER_MINUTE": "4",
                "MAX_BODY_BYTES": "1024",
                "MAX_QUESTION_CHARS": "200",
                "METRICS_TOKEN": "metrics-secret-token",
            }
        )
        self.services = build_services(
            self.settings,
            clock=self.wall_clock,
            mono_clock=self.mono_clock,
            chat_model=self.model,
        )
        self._seed()
        self.app = create_app(self.services)
        self.csrf = {"X-Requested-With": "policydesk"}

    def tearDown(self) -> None:
        self.services.close()
        self._tmp.cleanup()

    def _seed(self) -> None:
        self.asha = User(
            id="u-asha",
            tenant_id="acme",
            email="asha@acme.test",
            name="Asha",
            role="employee",
            department="engineering",
        )
        self.ravi = User(
            id="u-ravi",
            tenant_id="acme",
            email="ravi@acme.test",
            name="Ravi",
            role="admin",
            department="hr",
        )
        self.mia = User(
            id="u-mia",
            tenant_id="globex",
            email="mia@globex.test",
            name="Mia",
            role="admin",
            department="hr",
        )
        with self.services.db.session(write=True) as conn:
            repo.add_tenant(conn, "acme", "Acme Corp")
            repo.add_tenant(conn, "globex", "Globex Inc")
            repo.add_user(conn, self.asha, hash_password("asha-pass-123"))
            repo.add_user(conn, self.ravi, hash_password("ravi-pass-123"))
            repo.add_user(conn, self.mia, hash_password("mia-pass-123"))

        ingest_document(
            db=self.services.db,
            embedder=self.services.embedder,
            tenant_id="acme",
            actor_id="seed",
            doc_id="leave-policy",
            title="Annual Leave Policy",
            department="general",
            body="# Annual Leave\nFull time employees receive 20 days of annual paid leave each year.",
            now=self.wall_clock(),
        )
        ingest_document(
            db=self.services.db,
            embedder=self.services.embedder,
            tenant_id="acme",
            actor_id="seed",
            doc_id="salary-bands",
            title="Executive Salary Bands",
            department="hr",
            body="# Compensation\nExecutive base salary bands start at Band 8.",
            now=self.wall_clock(),
        )
        ingest_document(
            db=self.services.db,
            embedder=self.services.embedder,
            tenant_id="globex",
            actor_id="seed",
            doc_id="globex-leave",
            title="Globex Leave",
            department="general",
            body="# Leave\nGlobex staff receive 25 days of paid leave.",
            now=self.wall_clock(),
        )

    def _sign_in(self, client: TestClient, email: str, password: str) -> str:
        res = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            headers=self.csrf,
        )
        self.assertEqual(res.status_code, 200)
        return str(res.json()["token"])

    def test_01_health_and_security_headers(self) -> None:
        with TestClient(self.app) as client:
            res = client.get("/health")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["status"], "ok")
            for header, expected in SECURITY_HEADERS.items():
                self.assertEqual(res.headers.get(header), expected)
            self.assertTrue(res.headers.get("X-Request-Id"))
            self.assertEqual(res.headers.get("X-API-Version"), "1")

            api_res = client.get("/api/v1/health")
            self.assertEqual(api_res.status_code, 200)
            self.assertEqual(api_res.json()["db"], "ok")

    def test_02_static_web_served_and_traversal_blocked(self) -> None:
        with TestClient(self.app) as client:
            root = client.get("/")
            self.assertEqual(root.status_code, 200)
            self.assertIn("PolicyDesk", root.text)
            self.assertEqual(root.headers.get("X-Content-Type-Options"), "nosniff")

            traversal = client.get("/../../app/config.py")
            self.assertEqual(traversal.status_code, 404)

    def test_03_gateway_rejects_missing_csrf_header_for_cookie_post(self) -> None:
        with TestClient(self.app) as client:
            res = client.post(
                "/api/v1/auth/login",
                json={"email": "asha@acme.test", "password": "asha-pass-123"},
            )
            self.assertEqual(res.status_code, 403)
            self.assertEqual(res.json()["error"]["code"], "csrf_check")
            self.assertTrue(res.json()["error"]["request_id"])

    def test_04_gateway_allows_bearer_post_without_csrf_header(self) -> None:
        with TestClient(self.app) as client:
            token = self._sign_in(client, "asha@acme.test", "asha-pass-123")
            client.cookies.clear()
            res = client.post(
                "/api/v1/ask",
                json={"question": "How many annual leave days do employees receive?"},
                headers={"Authorization": f"Bearer {token}"},
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["status"], "answered")

    def test_05_gateway_rejects_oversized_and_invalid_content_length(self) -> None:
        with TestClient(self.app) as client:
            oversized = client.post(
                "/api/v1/ask",
                content="x" * 2000,
                headers=self.csrf,
            )
            self.assertEqual(oversized.status_code, 413)
            self.assertEqual(oversized.json()["error"]["code"], "too_large")

            bad_len = client.post(
                "/api/v1/ask",
                content="{}",
                headers={**self.csrf, "Content-Length": "abc"},
            )
            self.assertEqual(bad_len.status_code, 413)
            self.assertEqual(bad_len.json()["error"]["code"], "too_large")

    def test_06_protected_routes_require_sign_in_401(self) -> None:
        with TestClient(self.app) as client:
            me_res = client.get("/api/v1/auth/me")
            self.assertEqual(me_res.status_code, 401)
            self.assertEqual(me_res.json()["error"]["code"], "not_signed_in")

            ask_res = client.post(
                "/api/v1/ask",
                json={"question": "Annual leave?"},
                headers=self.csrf,
            )
            self.assertEqual(ask_res.status_code, 401)
            self.assertEqual(ask_res.json()["error"]["code"], "not_signed_in")

    def test_07_login_sets_samesite_strict_httponly_cookie_and_logout_revokes_session(self) -> None:
        with TestClient(self.app) as client:
            login_res = client.post(
                "/api/v1/auth/login",
                json={"email": "asha@acme.test", "password": "asha-pass-123"},
                headers=self.csrf,
            )
            self.assertEqual(login_res.status_code, 200)
            set_cookie = login_res.headers.get("set-cookie", "")
            self.assertIn("HttpOnly", set_cookie)
            self.assertIn("SameSite=Strict", set_cookie)
            token = login_res.json()["token"]

            me_res = client.get("/api/v1/auth/me")
            self.assertEqual(me_res.status_code, 200)
            self.assertEqual(me_res.json()["user"]["id"], "u-asha")

            logout_res = client.post("/api/v1/auth/logout", json={}, headers=self.csrf)
            self.assertEqual(logout_res.status_code, 200)

            after_cookie = client.get("/api/v1/auth/me")
            self.assertEqual(after_cookie.status_code, 401)

            after_bearer = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            self.assertEqual(after_bearer.status_code, 401)

    def test_08_login_rejects_bad_password_and_locks_after_five_failures(self) -> None:
        self.services.login_limiter = RateLimiter(100, clock=self.mono_clock)
        with TestClient(self.app) as client:
            for _ in range(5):
                bad = client.post(
                    "/api/v1/auth/login",
                    json={"email": "asha@acme.test", "password": "wrong"},
                    headers=self.csrf,
                )
                self.assertEqual(bad.status_code, 401)
                self.assertEqual(bad.json()["error"]["code"], "invalid_credentials")

            locked = client.post(
                "/api/v1/auth/login",
                json={"email": "asha@acme.test", "password": "asha-pass-123"},
                headers=self.csrf,
            )
            self.assertEqual(locked.status_code, 401)
            self.assertEqual(locked.json()["error"]["code"], "account_locked")

    def test_09_login_rate_limiter_returns_429_and_retry_after(self) -> None:
        with TestClient(self.app) as client:
            for _ in range(4):
                res = client.post(
                    "/api/v1/auth/login",
                    json={"email": "asha@acme.test", "password": "asha-pass-123"},
                    headers=self.csrf,
                )
                self.assertEqual(res.status_code, 200)

            limited = client.post(
                "/api/v1/auth/login",
                json={"email": "asha@acme.test", "password": "asha-pass-123"},
                headers=self.csrf,
            )
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.json()["error"]["code"], "rate_limited")
            self.assertTrue(int(limited.headers.get("Retry-After", "0")) >= 1)

    def test_10_expired_session_token_returns_401(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")
            self.wall_clock.advance(60 * 60)
            res = client.get("/api/v1/auth/me")
            self.assertEqual(res.status_code, 401)
            self.assertEqual(res.json()["error"]["code"], "not_signed_in")

    def test_11_ask_returns_cited_answer_and_uses_cache_on_repeat(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")
            first = client.post(
                "/api/v1/ask",
                json={"question": "How many annual leave days do employees receive?"},
                headers=self.csrf,
            )
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json()["status"], "answered")
            self.assertFalse(first.json()["cached"])
            self.assertEqual(len(first.json()["citations"]), 1)

            second = client.post(
                "/api/v1/ask",
                json={"question": "How many annual leave days do employees receive?"},
                headers=self.csrf,
            )
            self.assertEqual(second.status_code, 200)
            self.assertTrue(second.json()["cached"])
            self.assertEqual(self.model.calls, 1)

    def test_12_ask_rate_limit_enforces_429_and_refills_after_clock_advance(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")
            for _ in range(3):
                ok = client.post(
                    "/api/v1/ask",
                    json={"question": "How many annual leave days do employees receive?"},
                    headers=self.csrf,
                )
                self.assertEqual(ok.status_code, 200)

            limited = client.post(
                "/api/v1/ask",
                json={"question": "How many annual leave days do employees receive?"},
                headers=self.csrf,
            )
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.json()["error"]["code"], "rate_limited")

            self.mono_clock.advance(25.0)
            recovered = client.post(
                "/api/v1/ask",
                json={"question": "How many annual leave days do employees receive?"},
                headers=self.csrf,
            )
            self.assertEqual(recovered.status_code, 200)

    def test_13_ask_validates_empty_malformed_and_too_long_questions(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")

            bad_json = client.post("/api/v1/ask", content="{not-json", headers=self.csrf)
            self.assertEqual(bad_json.status_code, 400)
            self.assertEqual(bad_json.json()["error"]["code"], "invalid_input")

            empty_q = client.post("/api/v1/ask", json={"question": "   "}, headers=self.csrf)
            self.assertEqual(empty_q.status_code, 400)

            long_q = client.post("/api/v1/ask", json={"question": "a" * 201}, headers=self.csrf)
            self.assertEqual(long_q.status_code, 400)

    def test_14_docs_endpoint_enforces_department_and_admin_rbac(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")
            asha_docs = client.get("/api/v1/docs")
            self.assertEqual(asha_docs.status_code, 200)
            self.assertEqual([d["id"] for d in asha_docs.json()["documents"]], ["leave-policy"])

            forbidden_ingest = client.post(
                "/api/v1/docs",
                json={
                    "id": "new-policy",
                    "title": "New Policy",
                    "department": "general",
                    "body": "Everyone reads the handbook.",
                },
                headers=self.csrf,
            )
            self.assertEqual(forbidden_ingest.status_code, 403)
            self.assertEqual(forbidden_ingest.json()["error"]["code"], "forbidden")

            self._sign_in(client, "ravi@acme.test", "ravi-pass-123")
            created = client.post(
                "/api/v1/docs",
                json={
                    "id": "new-policy",
                    "title": "New Policy",
                    "department": "general",
                    "body": "# Rules\nEveryone reads the handbook before onboarding.",
                },
                headers=self.csrf,
            )
            self.assertEqual(created.status_code, 200)
            self.assertEqual(created.json()["status"], "created")

    def test_15_audit_endpoint_requires_admin_and_verifies_hash_chain(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")
            emp_res = client.get("/api/v1/audit")
            self.assertEqual(emp_res.status_code, 403)

            self._sign_in(client, "ravi@acme.test", "ravi-pass-123")
            admin_res = client.get("/api/v1/audit")
            self.assertEqual(admin_res.status_code, 200)
            self.assertTrue(admin_res.json()["chain_valid"])
            self.assertTrue(
                all(e["tenant_id"] == "acme" for e in admin_res.json()["entries"])
            )

    def test_16_tickets_are_tenant_and_role_isolated(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")
            created = client.post(
                "/api/v1/tickets",
                json={
                    "subject": "VPN certificate renewal",
                    "detail": "My engineering laptop VPN cert expires tomorrow.",
                    "department": "engineering",
                },
                headers=self.csrf,
            )
            self.assertEqual(created.status_code, 201)
            ticket_id = created.json()["ticket"]["id"]

            emp_update = client.post(
                f"/api/v1/tickets/{ticket_id}/status",
                json={"status": "resolved"},
                headers=self.csrf,
            )
            self.assertEqual(emp_update.status_code, 403)

            # Globex admin cannot see or mutate Acme's ticket
            self._sign_in(client, "mia@globex.test", "mia-pass-123")
            mia_list = client.get("/api/v1/tickets")
            self.assertEqual(mia_list.json()["tickets"], [])
            cross_update = client.post(
                f"/api/v1/tickets/{ticket_id}/status",
                json={"status": "resolved"},
                headers=self.csrf,
            )
            self.assertEqual(cross_update.status_code, 404)

            # Acme admin can resolve Acme's ticket
            self._sign_in(client, "ravi@acme.test", "ravi-pass-123")
            ravi_update = client.post(
                f"/api/v1/tickets/{ticket_id}/status",
                json={"status": "resolved"},
                headers=self.csrf,
            )
            self.assertEqual(ravi_update.status_code, 200)
            self.assertEqual(ravi_update.json()["status"], "resolved")

    def test_17_my_data_returns_and_deletes_only_current_users_interactions(self) -> None:
        with TestClient(self.app) as client:
            self._sign_in(client, "asha@acme.test", "asha-pass-123")
            client.post(
                "/api/v1/ask",
                json={"question": "How many annual leave days do employees receive?"},
                headers=self.csrf,
            )
            before = client.get("/api/v1/my-data")
            self.assertEqual(before.status_code, 200)
            self.assertEqual(len(before.json()["interactions"]), 1)

            deleted = client.delete("/api/v1/my-data", headers=self.csrf)
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(deleted.json()["deleted_interactions"], 1)

            after = client.get("/api/v1/my-data")
            self.assertEqual(after.json()["interactions"], [])

    def test_18_unhandled_exceptions_return_redacted_500_with_request_id(self) -> None:
        async def boom(_request):
            raise RuntimeError("secret-db-connection-string")

        self.app.routes.insert(0, Route("/api/v1/boom", boom, methods=["GET"], name="boom"))
        with TestClient(self.app) as client:
            res = client.get("/api/v1/boom", headers={"X-Request-Id": "req-check-0001"})
            self.assertEqual(res.status_code, 500)
            body = res.json()["error"]
            self.assertEqual(body["code"], "internal_error")
            self.assertEqual(body["message"], "Something went wrong on our side.")
            self.assertEqual(body["request_id"], "req-check-0001")
            self.assertNotIn("secret-db-connection-string", res.text)

    def test_19_metrics_requires_valid_token_or_admin(self) -> None:
        with TestClient(self.app) as client:
            unauth = client.get("/api/v1/metrics")
            self.assertEqual(unauth.status_code, 401)

            bad_tok = client.get(
                "/api/v1/metrics",
                headers={"Authorization": "Bearer wrong-token"},
            )
            self.assertEqual(bad_tok.status_code, 401)

            ok_tok = client.get(
                "/api/v1/metrics",
                headers={"Authorization": "Bearer metrics-secret-token"},
            )
            self.assertEqual(ok_tok.status_code, 200)
            self.assertIn("requests_total", ok_tok.json()["counters"])

    def test_20_request_id_sanitization_replaces_unsafe_header(self) -> None:
        with TestClient(self.app) as client:
            res = client.get("/health", headers={"X-Request-Id": "bad\nheader\tvalue"})
            self.assertEqual(res.status_code, 200)
            rid = res.headers.get("X-Request-Id", "")
            self.assertTrue(len(rid) == 16 and rid.isalnum())

    def test_21_discover_routes_finds_all_api_modules(self) -> None:
        routes = discover_routes()
        paths = {(r.path, tuple(sorted(r.methods))) for r in routes if isinstance(r, Route)}
        self.assertIn(("/health", ("GET", "HEAD")), paths)
        self.assertIn(("/api/v1/auth/login", ("POST",)), paths)
        self.assertIn(("/api/v1/ask", ("POST",)), paths)
        self.assertIn(("/api/v1/docs", ("GET", "HEAD")), paths)
        self.assertIn(("/api/v1/tickets", ("POST",)), paths)

    def test_22_rate_limiter_prunes_idle_buckets_above_ten_thousand(self) -> None:
        clock = _FakeClock(100.0)
        limiter = RateLimiter(10, clock=clock)
        for idx in range(10_005):
            self.assertEqual(limiter.check(f"idle-{idx}"), 0)
        clock.advance(120.0)
        self.assertEqual(limiter.check("fresh-key"), 0)
        self.assertEqual(len(limiter._buckets), 1)

    def test_23_gateway_rejects_chunked_or_unheadered_oversized_body(self) -> None:
        with TestClient(self.app) as client:
            res = client.post(
                "/api/v1/ask",
                content="x" * 1500,
                headers=self.csrf,
                include_content_length=False,
            )
            self.assertEqual(res.status_code, 413)
            self.assertEqual(res.json()["error"]["code"], "too_large")


if __name__ == "__main__":
    unittest.main(verbosity=2)
