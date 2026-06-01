# Project AtlasCare - Deliberate Trade-offs

This document records the engineering choices that were made *deliberately* for a prototype delivered under time constraint, the reasoning behind each, and what would change for production. 

The thread running through all of them: **choose the simplest thing that is correct at prototype scale, and leave a clean seam to swap it for the production version.** Premature infrastructure would have added complexity and setup friction.

## 1. Synchronous endpoints, not async

**Choice.** The FastAPI endpoints are plain `def`, not `async def`, and the LLM client calls are synchronous.

**Why this choice was made** The service is I/O-bound and latency is dominated almost entirely by the LLM round-trips - App's own traces show tool calls at ~0 ms and `llm_ms` essentially equal to total latency. `async` does not make a single request faster; it lets one process juggle *many concurrent* requests without tying up a thread per request. For a prototype exercised with a handful of sequential requests, that concurrency benefit is invisible. FastAPI also runs sync handlers in a threadpool, so they are correct and non-blocking as written.

**Trade-off Cost.** Lower peak concurrency per process than an async implementation would achieve.

**What changes for production.** Switch to `async def` endpoints with an async HTTP client (e.g. the async OpenAI client) so a single instance can hold many in-flight LLM calls efficiently.

## 2. In-memory stores, single process

**Choice.** Sessions and the four datasets live in memory (a module-level dict and a cached loader), not in an external store.

**Why this choice was made.** It is the simplest thing that is correct for a single-instance deployment: no database to provision, no Redis to run, no connection strings for an evaluator to configure - clone, install, set one API key, run. The data layer is small and read-mostly. The session store is thread-locked so it is correct under FastAPI's threadpool.

**Trade-off Cost.** It is single-process: run multiple workers and each has its own copy of the sessions, so a customer whose two turns land on different workers loses continuity. State is also non-persistent across restarts. This is the main thing standing between the current architecture and horizontal scaling, and it is documented as such.

**What changes for production.** Move sessions to a shared store (Redis or a database) with TTL expiry, and the datasets to the real OMS/CRM/KB/Payments systems or a database. Crucially, this is a *contained* change: reads and writes already go through `session.py` and `data_store.py`, so the swap touches those modules, not the agent or the tools.

## 3. No database - kept deliberately simple

**Choice.** No relational or document database; data is JSON files loaded at startup, validated against the provided schemas.

**Why.** The provided datasets are small, fixed, and read-mostly, which is precisely the case where files are the right tool and a database is overkill. Keeping it simple also makes the submission trivial for a reviewer to run and reason about.

**Trade-off Cost.** No concurrent writes across processes, no query layer, no persistence guarantees - but all relevant when this apps goes to a production scale.

**What changes for production.** Back the tools with the genuine enterprise systems (or a database standing in for them). Because every tool already reads through `data_store` and returns plain dicts, the tool *interfaces* stay identical - only their implementations change.

## 4. Prompt-layer injection defence is secondary by design

**Choice.** The system prompt tells the model to treat customer text as data, but the real enforcement is in code (the cap, allowlists, validators).

**Why.** A prompt instruction can be talked past; a code check cannot. App deliberately treats the prompt as a weak, secondary layer and put authority in code, which is why an injection that fully convinces the model still cannot perform a blocked action (demonstrated by the over-cap refund being refused even when the model obeys the attacker).

**Trade-off Cost.** The model's *wording* can still be manipulated; only its *actions* are guaranteed safe. Full input-level injection defence is the solution for this problem which can implemented at production.

## Summary

| Trade-off | Prototype choice | Production change | Swap is |
|-----------|------------------|-------------------|---------|
| Concurrency | sync endpoints | async + async HTTP client | a rewrite of the call chain |
| Session state | in-memory, locked | Redis / DB with TTL | contained to session.py |
| Data | JSON files | DB / real systems | contained to data_store.py |
| Injection defence | code-side authority + prompt | + input-level red-teaming | additive |

