# Day 10: Retrieval (Hybrid Search and Measuring It)

## 1. Drill

1. **E-commerce recommender — exact signals vs. meaning signals:**
   - **Exact signals:** SKU/product ID, brand, size, price range, stock/warehouse availability, category ID, compatibility/model numbers, and past exact purchases.
   - **Meaning signals:** Natural-language search queries (*"breathable waterproof jacket for monsoon hiking"*), product descriptions, style/vibe similarity, and review sentiment themes.

2. **How to find the nearest 10 vectors among 10 million without reading all:**
   - Use an **Approximate Nearest Neighbor (ANN)** index such as **HNSW** (Hierarchical Navigable Small World graph) or **IVF-PQ** (Inverted File with Product Quantization, e.g. in PostgreSQL `pgvector` or a dedicated vector DB).
   - IVF partitions the 10M vectors into thousands of Voronoi clusters (centroids), searches only the nearest `nprobe` clusters (e.g., 20 clusters instead of all 10M vectors), and refines exact cosine distance on the small candidate set—or HNSW navigates a multi-layer proximity graph in logarithmic hops.

---

## 2. Build Summary (`policydesk/`)

- **`app/text.py`**: `tokens()` tokenizer stripping stop words and extracting lowercase alphanumeric terms.
- **`app/domain.py` & `app/embeddings.py`**: Added `Hit`, `Chunk.doc_title` / `Chunk.doc_id`, and `cosine` alias.
- **`app/retrieval.py`**: Implemented `bm25_scores()`, `reciprocal_rank_fusion()`, and `search()` with a documented relevance gate (`overlap >= needed or similar[index] >= min_similarity`).
- **`app/evaluation.py`**: Implemented `recall_at_k()`, `mean_reciprocal_rank()`, `precision_recall_f1()`, and `percentile()`.
- **`scripts/bench_retrieval.py`**: Latency benchmark across 100, 1,000, and 10,000 chunks.
- **`tests/test_retrieval.py`**: 6 tests including 3 custom Acme policy questions and `test_unrelated_questions_find_nothing`.
