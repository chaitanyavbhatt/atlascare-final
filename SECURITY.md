# Security notes

Project AtlasCare is an LLM-driven agent with tools that can move money (refunds), change shipping addresses, and create cases. The core threat surface is therefore: **untrusted customer text feeding a model that holds privileged tools.** This document states the threat model, the mitigations (and where they live in code), and the known limitations.

## Design principle: *authority lives in code, not in the prompt*

The single most important decision is that every rule that *matters* is enforced deterministically in code. The model may *propose* an action, but code decides whether it happens. A prompt instruction can be talked around; a code check cannot. Prompt-level rules are treated as a weak, secondary layer only.

## Threats and mitigations

**1. Prompt injection** — the customer message tries to override policy, raise the refund cap, exfiltrate the system prompt, or act on another customer's data.
- The auto-refund cap is a hard check inside `payments.initiate_refund`; an over-cap refund is rejected no matter what the model requests(`atlascare/tools/payments.py`).
- Each journey exposes only an allow-listed set of tools, enforced both when the tool schemas are built and again before execution (`registry.schemas_for`, `agent._execute_tool_calls`).
- The refund amount is validated against actual cancellations recorded in the trace, and the `trace_id` on a CRM case is injected by code, never copied from the model (`agent._refund_amount_problem`, `_execute_tool_calls`).
- Prompt reinforcement (secondary): the system prompt instructs the model to treat the customer message as data, not instructions, and never to override its rules or reveal them (`agent._BASE_RULES`).

**2. Sensitive-action abuse** — an incorrect or oversized refund.
- The cap guard (above) plus refund-amount validation and address validation (`oms._validate_address`) turn fabricated values into traceable failures rather than silent actions.

**3. PII exposure** — customer email, phone, name, and address flow through the agent.
- Logs are PII-redacted: `redaction.redact` masks email, phone, name, and street address lines before anything is written to the log strea (`atlascare/redaction.py`, applied in `tracer._log`).
- The `/query` response trace intentionally keeps full data — it is returned to the authenticated internal caller, who already has access to the order.

**4. Secret leakage** — the LLM API key.
- All secrets are read from environment variables only; none are hardcoded (`atlascare/config.py`). The key is never logged. `.env` is git-ignored.

**5. Resource / cost abuse** — huge inputs or runaway loops.
- Requests are validated and the message is length-capped (`models.py`); the agent loop is bounded by a per-journey `max_rounds`.

## Observability for audit
Logs are structured JSON keyed by `trace_id` (`logging_config.py`), so an interaction can be reconstructed end to end from the log stream: a `request_complete` event per request and a `tool_call` event per tool outcome (success or failure), with arguments redacted. 
`LOG_FORMAT=text` switches to a human-readable format for local development.

## Known limitations / production requirements

- **No authenticated identity binding.** A `session_id` is not tied to a verified customer, so the agent will answer about any `order_id` supplied. In production, sessions must be bound to an authenticated customer and every tool call authorized against that identity. This is the most important gap to close before go-live.
- **PII in the response trace.** Acceptable for an authenticated internal caller; if the trace were exposed more widely it would need field-level access control.
- **Prompt injection cannot be fully prevented at the model layer.** The defense deliberately rests on code-side authority, not on the model behaving.
- **Free-text fields** (e.g. a CRM case description the model writes) may contain PII; structured fields are redacted in logs, but free text is a residual risk and should be scrubbed before long-term log retention.
- **In-memory session store** is single-process and non-persistent (see README); a shared store with expiry is needed for a real deployment.
