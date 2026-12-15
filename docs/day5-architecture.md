# Day 5: C4 Architecture, Options & Trade-offs

## 1. Drill: Exam Results Portal (Huge Read Traffic for 1 Hour)

### C4 Context
```mermaid
flowchart LR
    S["Student / Parent<br/>(Person)"] -->|"Views exam results (HTTPS)"| Portal["Exam Results Portal<br/>(Software System)"]
    Admin["Exam Board Staff<br/>(Person)"] -->|"Uploads & publishes results (HTTPS)"| Portal
    Portal -->|"Authenticates student IDs"| IdP["University Identity Provider<br/>(External System)"]
```

### C4 Containers
```mermaid
flowchart TB
    S["Student Browser"] -->|"GET /results/{id} (HTTPS)"| CDN["CDN / Edge Cache<br/>(Cloudflare / CloudFront)"]
    CDN -->|"Cache miss"| API["Stateless Read API<br/>(Auto-scaled Web Containers)"]
    API -->|"Read result JSON"| Cache["In-Memory Cache<br/>(Redis)"]
    Cache -->|"Cache miss"| DB[("Read-Replica Database<br/>(PostgreSQL)")]
    Admin["Exam Staff"] -->|"Batch publish CSV/JSON"| Ingest["Publisher Worker"]
    Ingest -->|"Write results"| Primary[("Primary Database")]
    Primary -->|"Replicate"| DB
```

### Options & Trade-offs
1. **Pre-rendered static JSON/HTML behind a CDN:** Handles massive 1-hour read spikes at near-zero compute cost, **but** publishing corrections or revoking a single student's result requires cache invalidation and batch regeneration.
2. **Stateless API + Redis cache + PostgreSQL read replicas:** Supports live per-student authorization and instant corrections, **but** has higher infrastructure cost and risks a cold-cache thundering herd at minute 0.

---

## 2. Three Architectures for PolicyDesk

### Option 1: Simplest (Single-Process Monolith + SQLite)
```mermaid
flowchart LR
    U["Employee Browser"] -->|"HTTPS"| App["Single Web App + API"]
    App -->|"Read/Write"| SQLite[("SQLite + Local Disk")]
    App -->|"Filtered chunks + prompt"| LLM["Hosted LLM API"]
```
- **Cost drivers:** Single small VM/PaaS instance + LLM tokens.
- **Main failure:** Single machine disk loss or ephemeral PaaS restart wiping SQLite.
- **Security boundary:** App server filters documents by `user.department` before calling the LLM.
- **Team skills needed:** Basic HTTP backend, HTML/JS, SQLite, keyword/vector search.

### Option 2: Balanced (Stateless App + Managed PostgreSQL/pgvector + Redis)
```mermaid
flowchart TB
    U["Employee Browser"] -->|"HTTPS"| Proxy["Reverse Proxy / TLS"]
    Proxy --> API["Stateless API Instances (2x)"]
    API -->|"SSO / OIDC"| IdP["Company Identity Provider"]
    API -->|"Row-Level Security"| PG[("Managed PostgreSQL + pgvector")]
    API -->|"Cache frequent Q&A"| Redis[("Redis Cache")]
    API -->|"Allowed chunks"| LLM["Hosted LLM API"]
```
- **Cost drivers:** Managed Postgres, 2 app containers, Redis, LLM tokens.
- **Main failure:** LLM outage/rate limits or DB connection exhaustion.
- **Security boundary:** OIDC auth + PostgreSQL Row-Level Security (RLS) enforcing department isolation in the DB.
- **Team skills needed:** SQL + RLS, `pgvector`, OIDC, containers, observability.

### Option 3: Most Scalable (Multi-Service Event-Driven + Dedicated Vector DB)
```mermaid
flowchart TB
    U["Employee Browser"] --> CDN["CDN + WAF"]
    CDN --> GW["API Gateway + AuthZ"]
    GW --> QA["Q&A Service"]
    GW --> HD["Helpdesk Service"]
    QA --> Cache[("Distributed Cache")]
    QA --> Vec[("Dedicated Vector DB")]
    QA --> LLM["LLM Gateway"]
    HD --> Queue["Message Queue"]
    Queue --> Worker["Ticket & Audit Workers"]
    Worker --> PG[("PostgreSQL Cluster")]
```
- **Cost drivers:** Gateway, microservices, vector cluster, message broker, multi-region DB, SRE ops.
- **Main failure:** Distributed partial failures / vector index drift against policy updates.
- **Security boundary:** mTLS/JWT service auth, ABAC metadata filtering, PII-redacting LLM gateway.
- **Team skills needed:** Distributed systems, Kubernetes, async queues, vector tuning, security engineering.

### Recommendation & What Evidence Would Change My Mind
Start with **Simplest** for the MVP, and upgrade to **Balanced** (PostgreSQL with RLS) once multiple concurrent users rely on persistent tickets or search exceeds target latency.

- **Move from Simplest to Balanced sooner if:** ephemeral hosts wipe SQLite, concurrent ticket writes hit lock errors, or search exceeds 300ms.
- **Move from Balanced to Most Scalable only if:** PolicyDesk serves >50,000 employees across multiple regions with >100 QPS sustained load.

---

## 3. Prove It (2-Minute Defense)
- **Pitch:** We chose synchronous REST over streaming (ADR 8) because PolicyDesk's hardest requirement is access control and citation correctness, not typing animation. Waiting ~1 second for a complete JSON response ensures permission checks, `"model not called"` short-circuiting, and `[1]` citation verification run before any text reaches the screen.
- **Rebuttal to streaming:** Streaming helps 500-word essays, not 1–3 sentence policy answers. Behind a thin API client wrapper, migrating to SSE later is straightforward if P95 latency exceeds 3 seconds.

---

## 4. Break It on Purpose: Data Must Stay Inside the Company Network
- **LLM Hosting:** Replace external SaaS LLM APIs with an internal self-hosted model (vLLM/Ollama on internal GPUs) or private-VPC endpoint.
- **Hosting & Ingress:** Move off public URLs to internal servers behind the corporate VPN / private zero-trust tunnel; remove public CDN caching.
- **Authentication:** Use internal Corporate SSO (SAML/OIDC with internal IdP).
- **Storage & Search:** Keep SQLite/PostgreSQL + `pgvector` and local embedding models inside the private subnet.
- **Telemetry:** Send audit logs and errors only to internal log sinks—disable third-party external APM tools.
