# Day 9: Documents into Knowledge (Chunking & Embeddings)

## 1. Drill

1. **Invoice processing: which fields need exact extraction, and which need search?**
   - **Exact extraction (structured fields / SQL):** Invoice number, vendor ID/tax ID, issue date, due date, currency, line-item quantities/prices, subtotal, tax, and total amount. These need deterministic parsing and exact arithmetic—approximate vector similarity would risk corrupting numbers or IDs.
   - **Search (embeddings / full-text):** Line-item descriptions, payment terms, scope-of-work notes, exception memos, and dispute comments. Users search these by meaning or partial wording (e.g., *"cloud hosting charges for March"* or *"late fee waiver"*).

2. **What breaks if two embedding models are mixed in one index?**
   - Vectors from different models live in incompatible coordinate spaces (often with different dimensions too). Cosine similarity scores become meaningless or raise dimension errors, relevant chunks stop matching queries, and similarity thresholds (`min_similarity`) break—which is why `embed_model` must be stored per chunk and filtered in SQL.

---

## 2. Build & Verification (`policydesk/`)

- **`app/chunking.py`**: `split_sections()`, `split_words()`, and `chunk_document()` (splits at Markdown headings, then into 120-word windows with 20-word overlap).
- **`app/embeddings.py`**: `OfflineEmbedder` deterministic word + n-gram embedder implementing `Embedder`.
- **`app/ingest.py`**: `SAFE_ID`, `parse_front_matter()`, and `ingest_document()` (validates inputs, skips unchanged content via SHA-256 `content_hash`, embeds outside any transaction, replaces document & cascaded chunks in one write transaction, bumps `version`, and appends an audit entry).
- **`data/docs/acme/remote-work-policy.md`** (plus `leave-policy.md`, `oncall-playbook.md`, `salary-bands.md`) and **`scripts/seed.py`** (idempotent seeding).
- **`tests/test_ingest.py`**: 6 tests verifying word overlap, heading/window chunking, front matter parsing, unchanged-skip idempotency, version/chunk replacement + audit chain, and validation/error safety.
