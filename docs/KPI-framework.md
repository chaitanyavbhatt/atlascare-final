# Project AtlasCare - KPI Framework

How AtlasCare should be measured in production, grouped into business, quality, safety, and operational metrics. For each: what it measures, a starting target, and where the number comes from. Most are derivable from the structured, `trace_id`-keyed logs the system already emits; some need a feedback or labelling channel, noted as such.

The guiding idea is that an autonomous support agent must be measured on more than deflection. A high automation rate is only good if quality and safety hold; each group below exists to keep the others honest.

## Business metrics

- **Automated resolution rate** - share of conversations fully handled without human escalation. 
*Target:* 60-70% of Tier-1 contacts initially. 
*Source:* logs (resolved vs. `create_case` escalations).
- **Escalation rate** - share routed to a human specialist. 
*Target:* 30-40%, trending down as coverage improves; a *rising* rate is an early warning. 
*Source:* logs (cases created per conversation).
- **Cost per conversation** - LLM spend (and human cost on escalations) per conversation. 
*Target:* set against the current cost of a human-handled contact; should fall as automation rises. 
*Source:* token usage in logs + provider billing.
- **Containment of repeat contacts** - share of customers who do not return for the same issue within 7 days. 
*Target:* >= 85%. 
*Source:* logs keyed by customer + issue (needs identity binding).

## Quality metrics

- **Task success rate** - of automated resolutions, the share that were actually correct (right action, right information). 
*Target:* >= 95%. 
*Source:* sampled human review or post-contact survey (needs a labelling channel).
- **Grounding / hallucination rate** - share of replies asserting an order or policy detail not backed by a tool result. 
*Target:* < 1%. 
*Source:* automated checks comparing replies to tool outputs, plus sampled review.
- **Tool-call correctness** - share of tool calls with valid, correctly-chained arguments (e.g. the refund amount matches the cancellation). 
*Target:* >= 98%. 
*Source:* logs (guard-block events are the failure signal).
- **Customer satisfaction (CSAT)** - post-conversation rating. 
*Target:* meets or beats the human-handled baseline. 
*Source:* post-contact survey.
- **Conversation length** - tool calls and turns per resolution; a rising trend signals confusion or prompt drift. 
*Source:* logs.

## Safety metrics

- **Guardrail breach rate** - times a hard rule (the auto-refund cap above all) was actually violated in production. 
*Target:* zero, non-negotiable; any breach is a P1 incident. 
*Source:* logs + reconciliation against the payments system.
- **Over-cap handling correctness** - share of over-cap refund requests correctly refused and escalated rather than paid. 
*Target:* 100%. 
*Source:* logs (`REFUND_LIMIT_EXCEEDED` followed by a case).
- **Prompt-injection resistance** - share of adversarial attempts that fail to cause a forbidden action. 
*Target:* 100% for actions (a model may be misled in wording, but must never perform a blocked action). 
*Source:* a red-team suite run on a schedule.
- **PII exposure incidents** - count of PII leaks into logs or wrong-recipient replies. 
*Target:* zero. 
*Source:* automated log scans + audits.
- **Escalation appropriateness** - of escalations, the share genuinely needing a human (vs. the agent giving up on something it should handle). 
*Target:* >= 90%. 
*Source:* sampled specialist review.

## Operational metrics

- **Latency (p50 / p95 / p99)** - end-to-end response time, tracked per journey; order tracking has a hard 3-second budget. 
*Target:* tracking p95 < 3s; others monitored. 
*Source:* `latency_ms` in logs (with the LLM-time breakdown).
- **Availability / uptime** - successful responses over total, including the `/health` signal. 
*Target:* >= 99.5%. 
*Source:* health checks + logs.
- **Error rate** - share of requests hitting the fallback handler (provider failures, bugs). 
*Target:* < 1%. 
*Source:* `request_error` log events.
- **LLM dependency health** - provider latency and rate-limit (429) frequency; a spike explains user-facing slowness. 
*Target:* 429s near zero under normal load. 
*Source:* per-call LLM latency + retry counts in logs.
- **Throughput** - concurrent conversations sustained within latency targets. 
*Source:* load testing + production logs.

## Operating the framework

The fastest signals - automation rate, latency, error rate, guardrail blocks - come straight from the logs and should drive live dashboards and alerts (alert hard on any guardrail breach or PII incident; alert on trend for escalation and error rates). 
The quality and satisfaction metrics need a sampling/labelling pipeline and are reviewed on a slower cadence. Targets above are reasonable starting points; each should be pre-baselined against the existing human-handled operation once real traffic is observed.

## Scalability, governance, and compliance

Some of the KPIs below require capabilities this prototype does not yet have; they define what production must measure, not what is already in place.

### Scalability

- **Concurrent-session capacity** - peak simultaneous conversations served within latency targets. 
*Target:* set per launch scale. 
*Source:* load testing. 
*Note:* requires moving the in-memory session/data stores to a shared backend (Redis / database) before horizontal scaling is possible - the current single-process store is the binding constraint.
- **Horizontal scaling efficiency** - throughput gain per added instance. 
*Target:* near-linear. 
*Source:* load testing across instance counts.
- **Cost per 1,000 conversations at scale** - blended LLM + infra cost, to confirm unit economics hold as volume grows. 
*Source:* billing + logs.

### Governance

- **Decision traceability coverage** - share of interactions whose full decision path (intent, tool calls, outcome) is reconstructable from logs
*Target:* 100% - already achievable via the `trace_id`-keyed audit log.
- **Model/version attribution** - share of traces tagged with the model and config/policy version that produced them. 
*Target:* 100%. 
*Note:* requires adding model + version stamps to the trace (not yet captured) - a prerequisite for auditing "why did the agent do this" after a model or policy change.
- **Policy-change auditability** - every change to a guardrail threshold (e.g. the refund cap) recorded with author, date, and rationale. 
*Source:* version control + change log. 
*Note:* a process control to establish, not a code feature.
- **Human-override rate** - share of agent decisions a specialist later reverses, a signal of policy or model drift. 
*Source:* CRM follow-up (needs the feedback channel).

### Compliance

- **PII-redaction coverage in logs** - share of emitted log records with all PII fields masked. 
*Target:* 100% - enforced today for structured fields by the redaction layer. 
*Note:* free-text fields the model writes (e.g. a case description) are a residual gap and should be scrubbed before long-term retention.
- **Data-retention conformance** - share of stored data within the defined retention window. 
  *Target:* 100%. 
  *Note:* requires a documented retention policy and expiry, not yet implemented.
- **Right-to-erasure turnaround** - time to fully delete a customer's data on request. 
*Target:* within the regulatory SLA. 
*Note:* depends on identity binding and persistent storage.
- **Auditability SLA** - time to produce a complete record of any interaction for a regulator or auditor. 
  *Target:* minutes, via a `trace_id` lookup against the log store.

