# Day 7: Data Model, Tenant Isolation, and Audit

## 1. Drill: Multi-Tenant Learning Platform (Many Colleges)

| Model | How it works | Trade-offs | One best reason to choose it |
|---|---|---|---|
| **Shared tables (`tenant_id` column)** | All colleges share one database and one set of tables, scoped by `tenant_id` (plus PostgreSQL RLS). | Lowest infrastructure and migration cost, simple connection pooling; requires strict tenant filtering and index discipline. | **Fastest, lowest-cost scaling** when onboarding hundreds or thousands of small colleges on a lean budget. |
| **One schema per college** | One database cluster, with a separate PostgreSQL schema (`college_a.courses`, `college_b.courses`) per tenant. | Stronger logical separation and per-college backup/restore; schema migrations must loop across every tenant and connection pools need schema switching. | **Clean per-college data export or customization** while still managing a single PostgreSQL server. |
| **One database per college** | Each college gets its own dedicated database instance or database file. | Strongest physical isolation, noisy-neighbor protection, and independent scaling/residency; highest operational and cost overhead. | **Strict regulatory or regional data-residency requirements** (for example, a large university requiring dedicated encryption keys, region pinning, or zero shared blast radius). |

---

## 2. Build Summary (`policydesk/`)

- **`app/domain.py`**: Defines `AppError`, `RateLimited`, `Completion`, `User` (`readable_departments()`), and `Chunk`.
- **`app/migrations/001_init.sql`**: Creates `tenants`, `users`, `documents`, `chunks`, and `audit_log` tables using `IF NOT EXISTS` and composite `(tenant_id, ...)` keys/indexes.
- **`app/db.py`**: Implements `Database` with explicit `BEGIN` / `BEGIN IMMEDIATE` transactions, automatic rollback on error, WAL + foreign key pragmas, and idempotent `migrate()`.
- **`app/repo.py`**: Implements parameterized-only SQL queries, `_access_filter(user)` enforcing `tenant_id` and `department` in SQL, tenant-scoped `corpus_version`, login lockout updates, and a SHA-256 hash-chained `audit_log` (`add_audit` + `verify_audit_chain`).
- **`db/postgres/schema_rls.sql` & `db/postgres/rls_test.sql`**: PostgreSQL 16 Row Level Security policy (`FORCE ROW LEVEL SECURITY` + `current_setting('app.tenant_id', true)`) and cross-tenant isolation test script.
