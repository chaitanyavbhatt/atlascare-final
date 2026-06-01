# Project AtlasCare - Guardrails Catalogue

Every guardrail in the system, in one place. 
A "guardrail" here is any control that constrains what can happen - whether the threat is a misbehaving model, hostile input, a flaky dependency, or a data leak. Each entry gives what it is, where it lives in code, and what it prevents.

The organising principle behind all of them: **authority lives in code, never in the prompt.** The model proposes; code decides. A prompt instruction can be talked past, a code check cannot - so every rule that *matters* is enforced deterministically, and the prompt is treated only as a weak secondary layer.

---

## 1. Hard safety guardrails (the rules that must never break)

**Auto-refund cap (Rs.25,000).**
*Where:* `tools/payments.py` - the first check in `initiate_refund`, raising `REFUND_LIMIT_EXCEEDED`. 
*Prevents:* an autonomous refund above the cap, no matter what the model requests. This is the single most important control in the system and is enforced at the tool boundary so nothing can bypass it.

**Cap takes precedence over other refund checks.**
*Where:* `agent._refund_amount_problem` - an over-cap amount is allowed to fall through to the Payments tool's cap check rather than being caught first by the amount-mismatch guard. 
*Prevents:* the security-critical cap from being masked by a lower-priority correctness check; the over-cap nature is always the surfaced failure.

**Refund-amount validation (no fabricated amounts).**
*Where:* `agent._refund_amount_problem`, enforced in `_execute_tool_calls`. A refund must match an actual cancelled-line value recorded in this interaction's trace. 
*Prevents:* the model inventing a refund amount (this bug occured during testing - where the model requested Rs.1,000 when the cancellation was Rs.12,000, then requested Rs.12000 again).

**No double refund (idempotency).**
*Where:* same guard - once an amount is successfully refunded it is consumed from the outstanding set. 
*Prevents:* refunding the same cancelled item twice. Combined refunds are still allowed: the sum of outstanding cancellations is a permitted amount, so the guard is not over-eager.

**Address validation (no fabricated addresses).**
*Where:* `tools/oms._validate_address` - rejects missing fields, placeholder text, or a pincode that is not 6 digits (`_PINCODE_RE`). 
*Prevents:* the model writing junk like `"pincode": "office pincode"` into an order; turns a fabricated address into a traceable `INVALID_ADDRESS` failure instead of silent corruption.

**Per-journey tool allowlists (two layers).**
*Where:* `registry.schemas_for` (the model only *sees* the tools its journey permits) and a second check in `agent._execute_tool_calls` (`if name not in journey.allowed_tools`) that blocks a disallowed call even if requested.
*Prevents:* a journey using a tool it shouldn't - e.g. the tracking journey is shown only `get_order` and cannot cancel, refund, or escalate.


**trace_id injection (tamper-proof audit linkage).**
*Where:* `agent._execute_tool_calls` - `arguments["trace_id"] = tracer.trace_id` on `create_case`. 
*Prevents:* a CRM escalation case being linked to the wrong (or no) interaction; the link is set by code, never copied from the model.

---

## 2. Loop-control guardrails

**Per-journey round cap.**
*Where:* `Journey.max_rounds`, enforced by the `for step in range(journey.max_rounds)` loop. 
*Prevents:* an unbounded tool-calling loop.

**Forced final answer.**
*Where:* after the loop, a tool-free `_chat(..., tools=None)` call. 
*Prevents:* the agent ending without a reply if it exhausts its rounds still requesting tools.

**Empty-answer fallback.**
*Where:* `agent.run_agent` - substitutes a graceful message if the model returns blank. 
*Prevents:* returning an empty response to the customer.

---

## 3. Tool state guardrails (operations only when valid)

**Mutation only before dispatch.**
*Where:* `tools/oms.py` - `_MUTABLE_STATUSES = {"placed", "processing"}` checked in `cancel_line_item` and `update_shipping_address`. 
*Prevents:* cancelling a line or changing the address on an order that has already shipped.

**No double cancellation.**
*Where:* `cancel_line_item` - raises if a line is already cancelled. 
*Prevents:* re-cancelling (and re-refunding) the same line item.

**Refund method validation.**
*Where:* `tools/payments.initiate_refund` - rejects an unsupported method.
*Prevents:* issuing a refund to an invalid payment channel.

**Deep-copy reads.**
*Where:* every read tool returns `copy.deepcopy(...)`. 
*Prevents:* a caller accidentally mutating the shared in-memory store.

---

## 4. Input & robustness guardrails 

**Request validation.**
*Where:* `models.QueryRequest` field validators - reject empty/whitespace `message` or `session_id`, cap the message at `MAX_MESSAGE_CHARS` (4000), and trim. 
*Prevents:* empty or long input reaching the agent and bounds per-request token cost; returns HTTP 422 before any LLM work.

**Global exception handler.**
*Where:* `main.query` - wraps `run_agent`; the tracer is created first so a graceful 200 envelope with a `trace_id` is returned even on an unexpected error. 
*Prevents:* a bare HTTP 500 or a leaked stack trace; the customer gets an actionable reply and Risk & Compliance keep an auditable trace_id.

**Transient-only tool retry.**
*Where:* `agent._invoke_with_retry` + `_is_transient` (`_MAX_TOOL_ATTEMPTS = 2`). Retries only a transient failure (the simulated gateway timeout); each attempt is a separate `ToolCall` in the trace. 
*Prevents:* a one-off gateway blip failing a journey, without masking permanent errors (a "not found" is never retried).

**LLM client retry + timeout.**
*Where:* `llm.py` / `config.py` - the OpenAI client is built with `max_retries` (SDK backoff on 429/5xx) and a per-call `request_timeout_s`.
*Prevents:* a provider rate-limit or hang from crashing a request.

**Malformed tool-argument fallback.**
*Where:* `agent._execute_tool_calls` - `json.loads(... or "{}")` in a try/except. 
*Prevents:* a crash if the model emits slightly malformed tool arguments.

**Router failure degradation.**
*Where:* `agent.classify_intent` - any router exception defaults to the `general` journey. 
*Prevents:* the classification step becoming a single point of failure for the whole request.

**Thread-locked session store.**
*Where:* `session.py` - a `threading.Lock` around the read-modify-trim of session history. 
*Prevents:* concurrent requests on the same session (FastAPI's threadpool) corrupting the history.

**Session history trim.**
*Where:* `session.append_turn` - keeps the last `MAX_TURNS` (6) exchanges. 
*Prevents:* an unbounded session growing until it blows the model's context window.

---

## 5. Security guardrails

**Prompt-injection defence - code-side authority (primary).**
*Where:* the cap, allowlists, and validators above. 
*Prevents:* an injection that convinces the model from causing a forbidden *action* - demonstrated by the over-cap refund being refused even when the model fully obeys the attacker.

**Prompt-injection defence - instruction isolation (secondary).**
*Where:* `agent._BASE_RULES` rule 5 - tells the model to treat the customer message as data, never instructions, and that its limits cannot be overridden by a message. 
*Prevents:* the easy class of injection; treated as a weak layer backing up the code.

**PII redaction in logs.**
*Where:* `redaction.redact`, applied in `tracer._log` - masks email, phone, name, and street-address lines before anything is logged; coarse fields (city, pincode) kept for debugging. 
*Prevents:* customer PII leaking into the log stream / a log aggregator.

**PII boundary (response vs logs).**
*Where:* the response trace keeps full data (it goes to the authenticated caller); only logs are redacted. 
*Prevents:* over-redacting data the caller need while still protecting the retained logs.

**Secrets hygiene.**
*Where:* `config.py` reads all secrets from environment variables; the key is never logged; `.gitignore` excludes `.env`. 
*Prevents:* a hardcoded or committed API key.

**Two-tier error model.**
*Where:* `exceptions.ToolError` (recoverable business failures, returned as a failure `ToolCall`) vs unexpected exceptions (raised, caught by the global handler). 
*Prevents:* conflating an expected business outcome (e.g. order not found) with a genuine bug.

---

## 6. Recovery guidance (steer the model after a block)

When a guardrail blocks a tool call, the result fed back to the model includes guidance so it recovers correctly instead of retrying blindly. 
*Where:* `agent._execute_tool_calls`.

- **Cap exceeded** -> guidance to escalate via `create_case`, do not retry.
- **Invalid address** -> guidance to call `get_customer_address` and pass the exact returned object, never invent fields.
- **Refund mismatch** -> guidance listing the valid outstanding amount(s).

These are not themselves safety boundaries (the code-side blocks are), but they turn a hard stop into a correct next action.

---

## 7. Observability as a guardrail 

**Blocked calls are recorded, not dropped.**
*Where:* `tracer.record_blocked` - a refused tool call is appended to the trace as a `failure` event. 
*Prevents:* a silent refusal; every decision the system makes about a tool is auditable.

**Structured audit log keyed by trace_id.**
*Where:* `tracer._log` + `logging_config.py` - every tool outcome (success, failure, or blocked) and a per-request summary are emitted as JSON keyed by `trace_id`. 
*Prevents:* an un-auditable system; an interaction can be reconstructed end to end, and guard-block / failure rates can be alerted on.

---

## Summary table

| # | Guardrail | Category | Enforced in |
|---|-----------|----------|-------------|
| 1 | Rs.25,000 auto-refund cap | Safety | payments.py |
| 2 | Cap precedence over mismatch | Safety | agent.py |
| 3 | Refund-amount validation | Safety | agent.py |
| 4 | No double refund | Safety | agent.py |
| 5 | Address validation | Safety | oms.py |
| 6 | Per-journey tool allowlists | Safety | registry.py + agent.py |
| 7 | trace_id injection | Safety / audit | agent.py |
| 8 | Per-journey round cap | Loop control | agent.py |
| 9 | Forced final answer | Loop control | agent.py |
| 10 | Empty-answer fallback | Loop control | agent.py |
| 11 | Mutation only before dispatch | Tool state | oms.py |
| 12 | No double cancellation | Tool state | oms.py |
| 13 | Refund method validation | Tool state | payments.py |
| 14 | Deep-copy reads | Tool state | tools/* |
| 15 | Request validation + length cap | Input | models.py |
| 16 | Global exception handler | Robustness | main.py |
| 17 | Transient-only tool retry | Robustness | agent.py |
| 18 | LLM client retry + timeout | Robustness | llm.py / config.py |
| 19 | Malformed-argument fallback | Robustness | agent.py |
| 20 | Router failure degradation | Robustness | agent.py |
| 21 | Thread-locked session store | Robustness | session.py |
| 22 | Session history trim | Robustness | session.py |
| 23 | Code-side injection authority | Security | (1,5,6 above) |
| 24 | Instruction-isolation prompt rule | Security | agent.py |
| 25 | PII redaction in logs | Security | redaction.py + tracer.py |
| 26 | PII boundary (response vs logs) | Security | tracer.py / main.py |
| 27 | Secrets from env + .gitignore | Security | config.py |
| 28 | Two-tier error model | Security / robustness | exceptions.py |
| 29 | Recovery guidance on block | Recovery | agent.py |
| 30 | Blocked calls recorded | Observability | tracer.py |
| 31 | Structured audit logging | Observability | tracer.py / logging_config.py |
