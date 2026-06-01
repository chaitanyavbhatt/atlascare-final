# Project AtlasCare - Call Flow

This traces one `POST /query` request from the entry point down to the datastore, and back up. The diagram reads top-to-bottom as the **call** direction (who calls whom); the notes after it describe what each layer **returns upward** to its caller. It is meant as a talk-through aid: start at the top, descend to the leaf, then narrate the values flowing back up.

## Call tree (top = entry, bottom = data)

```mermaid
flowchart TD
    A["POST /query<br/><i>main.query()</i>"] --> B["run_agent()<br/><i>agent.py — orchestrator</i>"]

    B --> C["classify_intent()<br/><i>route to a journey</i>"]
    B --> D["session.get_history()<br/><i>prior turns for this session</i>"]
    B --> E["_run_loop()<br/><i>controlled tool-calling loop</i>"]

    C --> F["_chat() → llm.chat()<br/><i>fast model: pick intent</i>"]

    E --> G["_chat() → llm.chat()<br/><i>reasoning model: decide tool calls</i>"]
    E --> H["_execute_tool_calls()<br/><i>allowlist + guards</i>"]

    H --> I["_refund_amount_problem()<br/><i>refund guard (reads trace)</i>"]
    H --> J["_invoke_with_retry()<br/><i>retry transient failures</i>"]

    J --> K["registry.invoke()<br/><i>name → callable</i>"]
    K --> L["tracer.record()<br/><i>time, run, log outcome</i>"]
    L --> M["tool function<br/><i>oms / crm / kb / payments</i>"]
    M --> N["get_store()<br/><i>in-memory data</i>"]

    G -. "loops: results fed back<br/>until final text answer" .-> E

    classDef entry fill:#1c3a5e,stroke:#4a9eff,color:#e6edf3;
    classDef orch fill:#2a2356,stroke:#7f77dd,color:#e6edf3;
    classDef llm fill:#1d4d3e,stroke:#3fb950,color:#e6edf3;
    classDef tool fill:#5a3a1a,stroke:#d29922,color:#e6edf3;
    classDef data fill:#2a333f,stroke:#8b98a8,color:#e6edf3;

    class A entry;
    class B,C,D,E,H,I,J,K orch;
    class F,G llm;
    class L,M tool;
    class N data;
```

## What each layer returns upward

Reading the return path from the bottom up - this is the half that makes the trace work, and the part worth narrating in a presentation:

- **`get_store()` → tool function.** Returns the raw order / customer / article / config data from memory. Tool functions take a deep copy on reads so callers can never mutate the store by accident.
- **tool function → `tracer.record()`.** Returns a structured result dict (e.g. `cancel_line_item` returns the refundable amount and the new order total), or raises a typed `ToolError` (e.g. `REFUND_LIMIT_EXCEEDED`) for an expected business failure.
- **`tracer.record()` → `registry.invoke()`.** Wraps the outcome - success or failure - in a `ToolCall` (name, arguments, status, latency, result/error), appends it to the trace, and emits one PII-redacted JSON audit line. Crucially it does **not** re-raise a `ToolError`; it returns the `ToolCall` so the agent can read `.status` and decide what to do.
- **`registry.invoke()` → `_invoke_with_retry()`.** Returns the `ToolCall`; the retry layer re-invokes only on a transient (gateway-timeout) failure, so a retried call shows as two `ToolCall`s in the trace.
- **`_execute_tool_calls()` → `_run_loop()`.** Returns the list of `(tool_call, result)` pairs. The loop turns each into a `tool` message and feeds it back to the reasoning model for the next round.
- **`_run_loop()` → `run_agent()`.** Returns the final reply text once the model stops requesting tools (or a forced tool-free answer if the round budget is hit).
- **`run_agent()` → `main.query()`.** Returns the reply string; the tracer
  (passed in by reference) now holds the full `tool_calls` list and the measured latency.
- **`main.query()` → HTTP.** Assembles the fixed contract envelope: `{response, trace: {trace_id, session_id, latency_ms, tool_calls}}`. 

## The loop is the one non-linear part

Every edge above is a simple call/return except one: `_run_loop` ↔ the reasoning model. The model proposes tool calls, the loop executes them through the layers below and feeds the results back, and the model decides its next move with that new information. That cycle - act, observe, decide - is what makes the system agentic rather than a fixed pipeline. Two bounds keep it safe: a per-journey round cap, and a forced final answer so it always terminates with a reply.
