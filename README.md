# Project AtlasCare

An agentic AI layer over Tier-1 retail customer support for Acme Retail Co. 
AtlasCare autonomously handles order tracking, multi-step order changes, and refunds via a Groq-hosted LLM, and safely escalates anything beyond its authority to a human specialist.

## Quick start

Requires Python 3.10, 3.11, or 3.12.

```bash
python -m venv .venv && source .venv/bin/activate    # For Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # then add your GROQ_API_KEY
uvicorn main:app
```

Then open http://127.0.0.1:8000/ for a demo UI, or use the API directly (below).

## Try it

```bash
curl http://127.0.0.1:8000/health

# Order tracking
curl -X POST http://127.0.0.1:8000/query -H "Content-Type: application/json" \
  -d '{"message": "Where is my order ORD-78321?", "session_id": "s1"}'

# Compound request (cancel + refund + reship)
curl -X POST http://127.0.0.1:8000/query -H "Content-Type: application/json" \
  -d '{"message": "For order ORD-78450, cancel item 2, refund it to my HDFC card, and ship the rest to my office address.", "session_id": "s2"}'

# Escalation (over the auto-refund cap)
curl -X POST http://127.0.0.1:8000/query -H "Content-Type: application/json" \
  -d '{"message": "My laptop from ORD-78501 arrived damaged. I want a full refund of Rs.42,000.", "session_id": "s3"}'
```

## API

`POST /query` - body `{"message": str, "session_id": str}`, returns:
```json
{
  "response": "string reply to the customer",
  "trace": {
    "trace_id": "trc-xxxxxxxx",
    "session_id": "s1",
    "latency_ms": 1234,
    "tool_calls": [
      {"name": "get_order", "arguments": {...}, "status": "success",
       "latency_ms": 2, "result": {...}, "error": null}
    ]
  }
}
```
`GET /health` - returns `{"status": "ok"}` with HTTP 200.

## How it works

A request is validated, routed by the Groq instant model into one of five journeys, then executed by a controlled tool-calling loop on the Groq reasoning/versatile model. Each journey has its own allow-listed tools and round budget, which structurally enforces the hard constraints (tracking makes exactly one lookup under 3s; escalation never calls payments). Every tool call runs through a tracer that records its outcome and through code-side guardrails (the Rs.25,000 refund cap, refund-amount and address validation, trace-id injection). See docs/architecture.md and guardrails.md

## Configuration (environment variables)

| Variable | Purpose | Default |
|----------|---------|---------|
| `GROQ_API_KEY` | Groq API key (required) | - |
| `GROQ_BASE_URL` | OpenAI-compatible endpoint | `https://api.groq.com/openai/v1` |
| `LLM_ROUTER_MODEL` | Fast model for intent routing | `llama-3.1-8b-instant` |
| `LLM_REASONING_MODEL` | Model for planning + replies | `llama-3.3-70b-versatile` |
| `LLM_MODEL` | If set, forces BOTH roles onto one model | (unset) |
| `LLM_TIMEOUT_S` | Per-call LLM timeout | `30` |
| `LLM_MAX_RETRIES` | SDK retries for transient errors | `2` |
| `LOG_FORMAT` | `json` (structured) or `text` | `json` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |
| `DATA_DIR` | Location of the JSON datasets | `./data` |
| `PAYMENTS_FAILURE_RATE` | Override the simulated gateway failure rate | (from config) |

Switching between the fast and strong models is config-only: set the two role
variables, or set `LLM_MODEL` to force both onto one model. No code changes.

## Tests & evaluation

```bash
pip install -r requirements-dev.txt
python -m pytest            # Deterministic tests, no network (LLM is faked)
python verify_groq.py       # Live: confirms Groq connectivity + tool calling
python smoke_journeys.py    # Live Non-Deterministic Tests: 5 scenarios, PASS/FAIL, non-zero exit on failure
```
Evaluation strategy, coverage, and scope boundaries: docs/test-plan.docx.

## Project layout

```
main.py                  FastAPI app: / (demo UI) + /query + /health
static/index.html        single-page demo UI (renders replies + execution traces)
requirements.txt         runtime dependencies
requirements-dev.txt     test dependencies
verify_llm_connection.py live connectivity + tool-calling check
smoke_journeys.py        live acceptance harness (5 scenarios)
atlascare/
  config.py              env-based settings + role->model resolution
  models.py              Pydantic request/response contract + input validation
  llm.py                 Groq (OpenAI-compatible) client, called by role
  agent.py               router + controlled per-journey execution loop
  registry.py            tool name->callable map + LLM tool schemas
  tracer.py              per-request trace + structured audit logging
  redaction.py           PII redaction for logs
  logging_config.py      JSON / text structured logging
  session.py             in-memory multi-turn session store
  data_store.py          loads the JSON datasets
  exceptions.py          domain (tool) exceptions
  tools/                 oms, crm, kb, payments
data/                    mock datasets (orders, customers, KB, payments)
schemas/                 the provided JSON schemas (data validated against these)
docs/                    architecture.md, KPI-framework.md, test-plan.docx
tests/                   60 tests across tools, agent, api, edge, security, contract
SECURITY.md              threat model and mitigations
```

## Documentation

- `docs/problem_statement.docx` - AtlasCare problem statement
- `docs/architecture.md` - system design, the agentic loop, guardrails, trade-offs
- `docs/KPI-framework.md` - business / quality / safety / operational (+ scalability, governance, compliance) metrics
- `docs/test-plan.docx` - evaluation strategy, coverage, out-of-scope, pre-go-live
- `docs/guardrails.md` - every safety / robustness / security control, where it lives and what it prevents
- `docs/call-flow.md` - end-to-end function call tree and what each layer returns
- `docs/trade-offs.md` - deliberate prototype-stage trade-offs and their reasoning
- `docs/future-improvements.md` - identified-but-deferred optimizations
- `SECURITY.md` - prompt-injection threat model, PII handling, known limitations

## Notes & limitations

The LLM stack is Groq (Llama 3.3 70B Versatile + Llama 3.1 8B Instant) via its OpenAI-compatible API. Tools are in-memory mocks backed by JSON conforming to the provided schemas. Sessions and data are in-memory and single-process. Sessions are not yet bound to an authenticated customer; iser identity binding is the top pre-production item (see future-improvements.md). All secrets are read from the environment; none are committed.
