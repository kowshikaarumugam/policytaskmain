# Day 13: The Answer Service (RAG, Cache, and Budget)

## 1. Drill

1. **A user's department changes at noon. Which cache entries could be wrong? Check the key.**
   - Look at `cache_key(user.tenant_id, user.role == "admin", sorted(user.readable_departments()), ...)`:
   - Because `readable_departments()` and `is_admin` are part of the cache key, once the user's record updates at noon, their **new department generates a completely new cache key**—so they will NOT receive stale answers from their old department's cache!
   - The old cache key stays isolated to the old `(is_admin, sorted(departments))` group and expires naturally at `cache_ttl_seconds`. (Only an in-flight request or a stale session token that still carries the old department before re-reading the DB would see the old key.)

2. **Multi-college platform: what else must join the cache key?**
   - **`college_id` / `tenant_id`** (so College A and College B never share answers)
   - **Role / cohort / program / campus** (e.g., `student` vs `faculty` vs `registrar`, or undergraduate vs graduate handbooks)
   - **Academic term / catalog year** (e.g., `2026-fall` rules differ from `2025-fall`)
   - **Locale / language** if the assistant translates or answers in regional languages

---

## 2. Build Summary (`policydesk/`)

- **`app/cache.py`**: Thread-safe `TTLCache` with LRU eviction + injectable clock, and SHA-256 `cache_key(*parts)`.
- **`app/cost.py`**: `cost_usd()`, `month_start()`, and `tokens_this_month()` querying tenant usage in `interactions`.
- **`app/guardrails.py`**: `looks_like_injection()` and `check_answer()` (canary leak guard, no links/images/HTML, citation range validation).
- **`app/rag.py`**: `PROMPT_VERSION`, `NOT_FOUND`, `BLOCKED`, `system_prompt()`, `build_user_message()`, and `RagService` (`find`, `_answer`, `ask`).
- **`tests/test_rag.py`**: 13 tests covering TTL/LRU cache, access-group cache isolation, monthly budget, injection blocking, canary/citation safety, degraded fallback, and corpus-version invalidation.
