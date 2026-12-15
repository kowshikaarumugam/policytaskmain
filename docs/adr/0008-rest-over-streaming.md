# ADR 8: Synchronous REST for Q&A and ticket actions, streaming later

Status: accepted

## Context
PolicyDesk answers short employee policy questions (1–3 sentences plus citations) and drafts Helpdesk tickets. Responses must be checked against department access rules and validated for citations before anything is shown to the user. The team runs a single small server on a minimal budget.

## Options
1. Synchronous REST (`POST /ask`, `POST /tickets`) returning complete JSON after access checks and citation verification.
2. Server-Sent Events (SSE) or WebSockets streaming partial tokens as the model generates them.

## Decision
Use synchronous REST endpoints for Q&A and ticket actions behind a clean client service wrapper.

## Consequences
- Access control, "not found" short-circuiting (`model not called`), and citation verification run cleanly before any byte reaches the UI—no partial restricted text or hallucinated links can flash on screen.
- Simple error handling, retries, caching, and automated testing with standard HTTP assertions.
- Perceived latency is higher if answers grow long (>3 seconds), and the UI cannot show a live typing effect.

## Revisit when
P95 response time for `POST /ask` exceeds 3.0 seconds in production, or PolicyDesk expands to long multi-paragraph document synthesis where time-to-first-token noticeably hurts employee satisfaction.
