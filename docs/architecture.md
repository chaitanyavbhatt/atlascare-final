# Project AtlasCare - Architecture

Project AtlasCare is an agentic layer over Tier-1 retail customer support. It autonomously handles order tracking, multi-step order changes, and refunds, and safely escalates anything that exceeds its authority. This document describes how it is built and why. Companion documents: SECURITY.md (threat model), docs/test-plan.md (evaluation), KPI-framework.md (metrics).

## Design principle

The system is built on one principle: ***every rule that matters is enforced in code, never left to the language model.*** 
The LLM is excellent at understanding a request and choosing what to do; it is not a reliable place to enforce a spending limit or a policy. So the model proposes actions and writes replies, but deterministic code decides whether a privileged action actually happens. This single idea explains the routing design, the guardrails, and the observability model below.

![architecture_diagram](architecture.png)

## Request flow

A request to `POST /query` (`{message, session_id}`) flows through five stages:

1. **Validate** - the request is validated (non-empty, length-capped) before any work begins.
2. **Route** - a fast, cheap model (*llama-3.1-8b-instant*) classifies the message into one of five journeys (track order, modify order, refund/escalate, knowledge question, general). Routing narrows the toolset and picks the execution strategy; if it fails, it degrades safely to a general handler rather than erroring.
3. **Execute** - a controlled tool-calling loop runs the chosen journey with a heavier reasoning model (*llama-3.1-70b-versatile*). Each journey carries its own system prompt, an allow-listed set of tools, and a maximum number of rounds.
4. **Act through tools** - the model requests tools; each call runs through a tracer that records its outcome, and through code-side guards that can refuse or correct it.
5. **Respond** - the reply plus a complete trace (`trace_id`, `session_id`, `latency_ms`, and every `tool_call`) is returned in the fixed contract shape.

```
POST /query → validate → route (fast model) → controlled loop (reasoning model)
                                                   │   ▲
                                          tool calls   tool results (fed back)
                                                   ▼   │
                                       tracer + guards + 4 mock tools
                                                   │
                                          reply + full trace
```

## The agentic loop, and why routing precedes it

A single open-ended reasoning loop would be simpler but cannot meet the journeys' hard constraints - order tracking must make exactly one lookup and stay under three seconds, while escalation must never call the payments tool. 
Rather than hoping a prompt enforces these, the router maps each request to a journey whose configuration enforces them structurally: the tracking journey exposes only the order-lookup tool, caps the loop at one round, forces that single tool, and uses the fast model. The compound-change journey gets a larger toolset and more rounds for planning. The loop itself is bounded: it stops when the model returns a final answer, and a forced tool-free call guarantees a reply even if the round budget is exhausted, so it can never spin or return nothing.

## Tool integration

The four required systems - OMS, CRM, Knowledge Base, and Payments - are implemented as an in-process tool layer backed by JSON datasets that conform to the provided schemas. In-process (rather than separate HTTP services) keeps the system fast and reliable under the latency budget; the data layer is isolated behind a small store so it could be swapped for a real database or remote API without changing any tool or agent code. Every tool is paired with an
OpenAI-style schema the model uses to call it, and reads return deep copies so a caller can never accidentally mutate shared state.

## Guardrails *(enforced in code)*

- **Auto-refund cap.** The Rs.25,000 limit is the first check inside the refund tool. An over-cap refund is refused regardless of what the model requests; the loop then steers the model to escalate via a CRM case. The cap takes precedence over all other refund checks.
- **Tool allowlists.** Each journey can only see and call its permitted tools, enforced both when schemas are built and again before execution.
- **Refund-amount validation.** A refund must match an actual cancelled-line value recorded in the trace and cannot be issued twice - this was actually caught as a real model failure (a fabricated amount and a duplicate refund) during live testing.
- **Address validation.** A fabricated or malformed address is rejected at the tool rather than silently corrupting an order.
- **Trace linkage.** The `trace_id` stamped on an escalation case is injected by code, never copied from the model, so every case is reliably auditable. 

## Observability

The tracer is the single point every tool call passes through, which makes it the natural home for both the response trace and the audit log. Each tool outcome - success, failure, or a guard-blocked attempt - is recorded on the trace and emitted as a structured JSON log line keyed by `trace_id`, so any interaction can be reconstructed end to end from the log stream. ]
Logs are PII-redacted (email, phone, name, street address masked) while the response trace, which goes only to the authenticated caller, retains full detail. Per-call LLM latency is tracked so a rate-limit backoff is visible as one slow call rather than hidden in the total. 

## Key decisions and trade-offs 
##### Also refer to Trade-offs.md

- **Router + controlled loop over a single open loop** - buys structural enforcement of the per-journey constraints, at the cost of one extra (cheap, fast) classification call per request.
- **Code-side authority over prompt-only rules** - the prompt asks the model to behave, but the cap, allowlists, and validators hold even if the model is fully talked past, e.g. by prompt injection. This is the system's core safety stance.
- **Role-based model selection** - callers request a role ("router" or "reasoning"), and the concrete model is resolved from configuration, so swapping between a fast and a strong model (or providers) is an environment change, not a code change. This absorbed a mid-build provider switch with no code edits. 
- **In-memory data and session stores** - simple and fast for the assignment; documented as the first thing to replace (with a database / Redis and expiry) for production.

## Known limitations

Sessions are not yet bound to an authenticated customer, so the agent will act on any order id supplied; user identity binding is the most important pre-production gap (see SECURITY.md and future-improvements.md). 
The data and session stores are in-memory and single-process. These are deliberate scoping choices for a prototype, documented rather than hidden. (see future-improvements.md)
