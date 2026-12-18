# Day 14 — A Secure Web API

## Drill Answers

### 1. HTTP Status Codes for Common Failure Cases
- **Not signed in:** `401 Unauthorized` (`code: "not_signed_in"` / `"invalid_credentials"`) — the caller has no valid session cookie or Bearer token.
- **Wrong role:** `403 Forbidden` (`code: "forbidden"`) — the caller is authenticated, but their role (`employee` vs `admin`) or CSRF check does not permit the action.
- **Bad input:** `400 Bad Request` (`code: "invalid_input"`) or `422 Unprocessable Entity` — malformed JSON, missing required fields, or validation failure (e.g., question longer than `MAX_QUESTION_CHARS`).
- **Too many requests:** `429 Too Many Requests` (`code: "rate_limited"`) — paired with a `Retry-After` header telling the client how many seconds to wait.
- **Model failure:**
  - When the downstream AI provider fails on a policy search that still found passages, PolicyDesk returns `200 OK` with `"status": "degraded"` and cites the closest retrieved passages (graceful degradation).
  - When a direct upstream provider gateway error has no fallback response, return `502 Bad Gateway` / `503 Service Unavailable` (`provider_error`) and never expose raw upstream stack traces or API keys.

### 2. Versioning the API Without Breaking Old Clients
1. **Explicit version prefix (`/api/v1/...`):** Keep `/api/v1` stable for existing clients while introducing breaking contract changes under `/api/v2/...` and advertising the active version via `X-API-Version`.
2. **Additive, backward-compatible evolution inside `v1`:** Add optional fields to responses and new endpoints rather than removing or renaming existing fields or changing status/error envelope shapes (`{"error": {"code", "message", "request_id"}}`).
3. **Deprecation before removal:** Announce deprecated endpoints with `Deprecation` and `Sunset` response headers (plus usage telemetry) so old mobile or web clients can upgrade before `v1` routes are retired.

---

## Implemented Architecture (`policydesk/`)
- `app/ratelimit.py`: Thread-safe token bucket `RateLimiter` (`check(key) -> int`) with idle-bucket pruning when active keys exceed `10,000`.
- `app/observability.py`: `ContextVar`-backed `request_id` propagation, structured JSON logging with secret-key redaction, and thread-safe `MetricsRegistry`.
- `app/auth.py`: Per-user salted `scrypt` password hashing (`hmac.compare_digest` verification), login lockout tracking (5 failures -> 300s lock), HMAC-SHA256 signed session tokens with DB-backed revocation (`sessions` table), `HttpOnly; SameSite=Strict` cookies, and `require_user`/`require_admin` guards.
- `app/services.py`: Composition root wiring `Settings`, `Database`, `OfflineEmbedder`, `ChatModel`, `TTLCache`, `RagService`, API & login `RateLimiter`s, and `MetricsRegistry`.
- `app/api/`: Auto-discovered route modules (`health.py`, `auth.py`, `ask.py`, `docs.py`, `tickets.py`) enforcing `401` sign-in, `403` RBAC, `429` rate limits, tenant isolation, and input validation.
- `app/main.py`: Single `Gateway` middleware checking `max_body_bytes` (`413 too_large`), CSRF (`X-Requested-With: policydesk` for cookie mutations -> `403 csrf_check`), request IDs, strict security headers (`CSP`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`), redacted `500` error envelopes, auto route discovery, and static asset serving from `web/dist`.
- `app/web.py`: Zero-dependency ASGI 3.0 & Starlette-compatible runtime (`Starlette`, `BaseHTTPMiddleware`, `Request`, `Response`, `JSONResponse`, `StaticFiles`, `TestClient`) allowing the full API and security test suite to run with Python 3.11 standard library alone.
