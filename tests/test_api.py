"""
Endpoint tests: Input validation and Global Exception Handler
"""

import pytest
from fastapi.testclient import TestClient
import main
from atlascare.models import MAX_MESSAGE_CHARS

client = TestClient(main.app)


def test_health_ok():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {
        "status": "OK",
        "service": "Project Atlascare",
        "version": "1.0"
    }

# --- input validation (handled before the agent runs, so no patching needed) ---

@pytest.mark.parametrize("payload", [
    {"message": "", "session_id": "s1"},                 # empty message
    {"message": "   ", "session_id": "s1"},              # whitespace only
    {"message": "hi", "session_id": ""},                 # empty session_id
    {"message": "hi"},                                   # missing session_id
    {"session_id": "s1"},                                # missing message
    {"message": "x" * (MAX_MESSAGE_CHARS + 1), "session_id": "s1"},  # too long
])
def test_invalid_requests_are_rejected(payload):
    r = client.post("/query", json=payload)
    assert r.status_code == 422


def test_valid_request_returns_contract_shape(monkeypatch):
    #Replace agent with deterministic stub
    monkeypatch.setattr(main, "run_agent", lambda msg, sid, tracer: "Here is your answer.")
    r = client.post("/query", json={"message": "Where is my order ORD-78321?", "session_id": "s1"})
    assert r.status_code == 200
    body = r.json()
    assert body["response"] == "Here is your answer."
    trace = body["trace"]
    assert trace["session_id"] == "s1"
    assert trace["trace_id"].startswith("trc-")
    assert "latency_ms" in trace and isinstance(trace["tool_calls"], list)


def test_message_is_trimmed_before_reaching_agent(monkeypatch):
    seen = {}
    def fake(msg, sid, tracer):
        seen["msg"] = msg
        return "ok"
    #Replace agent with deterministic stub
    monkeypatch.setattr(main, "run_agent", fake)
    client.post("/query", json={"message": "  hello  ", "session_id": "s1"})
    # validator stripped it
    assert seen["msg"] == "hello"  


# --- global exception handler ----------------------------------------------

def test_unexpected_error_returns_graceful_envelope(monkeypatch):
    def boom(msg, sid, tracer):
        raise RuntimeError("LLM provider unreachable")
    #Replace agent with deterministic stub
    monkeypatch.setattr(main, "run_agent", boom)

    r = client.post("/query", json={"message": "hello", "session_id": "s-err"})
    # Graceful: a valid 200 envelope, not a bare 500.
    assert r.status_code == 200
    body = r.json()
    assert "support team" in body["response"].lower()
    # The trace is still present and carries the reference id quoted to the user.
    trace = body["trace"]
    assert trace["session_id"] == "s-err"
    assert trace["trace_id"] in body["response"]
