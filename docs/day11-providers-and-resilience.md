# Day 11: Model Providers and Reliability

## 1. Drill

### 1) 100 users when the model takes 20 seconds — with vs. without a circuit breaker
```text
WITHOUT CIRCUIT BREAKER:
  100 users -> 100 requests -> all 100 block 20s+ waiting/retrying on hung LLM
  -> worker threads/connections fill up -> /ask, /tickets, and /health stall -> full outage

WITH CIRCUIT BREAKER (threshold = 3):
  Requests 1-3 -> fail/timeout -> breaker trips to OPEN
  Requests 4-100 -> fail fast in < 1 ms -> degraded_response() returns closest passages
  -> server stays fast and healthy; after 30s ONE half-open trial checks recovery
```

### 2) Where a second provider fits as backup, and what must be tested first
- **Where it fits:** Inside a `FallbackModel(primary, secondary)` implementing `ChatModel` (placed between `RagService` and the two `ResilientModel` instances, or catching `ProviderError` when the primary breaker is open).
- **What must be tested first:**
  1. **Data-privacy / compliance boundary:** Verify the secondary provider is approved for tenant/company data (never send confidential data to a free tier that logs prompts).
  2. **Contract & output parity:** Both adapters return `Completion`, obey system-prompt citation rules, and pass the retrieval/answer evaluation suite.
  3. **Failover & budget wiring:** Simulate primary `500`/`timeout` -> verify secondary answers, and confirm secondary token prices/counts map accurately to `cost.py`.

---

## 2. Why `GeminiModel` Counts Thinking Tokens
- Reasoning models (like Gemini 2.5/3+) emit `thoughtsTokenCount` in `usageMetadata` alongside `candidatesTokenCount`.
- Counting `output_tokens = candidatesTokenCount + thoughtsTokenCount` prevents under-reporting latency-driving token usage, billing cost, and monthly token budget limits.
