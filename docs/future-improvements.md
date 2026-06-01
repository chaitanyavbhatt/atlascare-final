# Project AtlasCare - Future Improvements

This is a register of improvements that were identified but deliberately not implemented, because at prototype scale they would add complexity or dependencies without a measurable gain. Each entry states what it is, why it helps, and why it was correctly deferred. This is the companion to docs/trade-offs.md: that document explains the structural choices, this one lists concrete next steps.

The ordering is roughly by impact-to-effort for a real deployment.

## Performance & scale

**Async endpoints + async LLM client.** Move from sync `def` handlers to `async` with an async HTTP client. 
*Helps:* far higher concurrent throughput per process for an I/O-bound, LLM-latency-dominated service. 
*Deferred:* invisible at the sequential request volumes a prototype sees, and it is a rewrite of the call chain rather than an addition - not worth the risk speculatively. The single biggest production change.

**Shared session/data store (Redis or Postgres).** Replace the in-memory stores with a shared backend with TTL expiry. 
*Helps:* enables horizontal scaling (any worker serves any session) and persistence across restarts. 
*Deferred:* the binding constraint for scale, but pure infrastructure with no behavioural change; reads/writes already route through `session.py` and `data_store.py`, so the swap is localized.

**Regex/keyword fast-path for routing.** For unambiguous messages (e.g. a bare order id, "where is my order"), short-circuit the LLM router with a cheap pattern match. 
*Helps:* removes one LLM round-trip from the most common journey, cutting both latency and cost. 
*Deferred:* J1 already lands well under its 3-second budget live, so there was no latency problem to solve; adding it now would be optimization without a measured need. Cleanly addable as a pre-check in `classify_intent`.

**Parquet (or a columnar store) over JSON for data.** Store the datasets in Parquet. 
*Helps:* faster load and far smaller footprint at realistic data volumes, with typed columns. 
*Deferred:* at the sample data's size (a handful of records) the difference is nil, and JSON keeps the data human-readable and trivially diffable for reviewers. Worth it only once data volume grows.

**Response caching for KB lookups.** Cache identical knowledge-base queries.
*Helps:* avoids repeated work for common policy/FAQ questions, reducing latency and token spend.
*Deferred:* premature without traffic data showing repeated queries; needs a cache-invalidation policy to be correct.

**Connection pooling + rate-limit-aware queuing.** Tune the HTTP client's connection reuse and add a queue that respects the provider's per-minute limits. 
*Helps:* smoother behaviour under load and fewer 429s than relying on SDK retry alone. 
*Deferred:* the SDK's built-in retry/backoff is sufficient at prototype volume; a real queue is only justified under sustained concurrent load.

## Governance & compliance

**Data retention + right-to-erasure.** A defined retention window with expiry, and the ability to delete a customer's data on request. 
*Helps:* regulatory compliance. 
*Deferred:* depends on persistent storage and identity binding, neither of which exists in the prototype.

## Security

**Authenticated identity binding.** Bind a `session_id` to a verified customer and authorize every tool call against that identity. 
*Helps:* closes the most important security gap - today the agent acts on any order id supplied. 
*Deferred:* out of scope for the assignment, but the #1 pre-production requirement (see SECURITY.md).

## Evaluation & operations

**Monitoring, dashboards, and alerting.** Build live dashboards and alerts on the structured `trace_id`-keyed logs (guard-block rate, failure rate, p95 latency, escalation volume). 
*Helps:* operational visibility and fast incident response. 
*Deferred:* the logs already emit everything required; standing up the monitoring stack is a deployment task, not a prototype one.


## Why deferral is the right call

Every item above is real and most are small. Implementing them now would trade the prototype's clarity and zero-setup runnability for capabilities that only pay off at production scale or under real traffic.
