"""API Contract Tests"""

from fastapi.testclient import TestClient

import main
from atlascare import registry

client = TestClient(main.app)

#Simulate an agent that records one tool call
def _fake_agent_with_one_tool(msg, sid, tracer):
    registry.invoke(tracer, "get_order", {"order_id": "ORD-78321"})
    return "Here is your order status."


def test_query_response_matches_contract_exactly(monkeypatch):
    monkeypatch.setattr(main, "run_agent", _fake_agent_with_one_tool)
    r = client.post("/query", json={"message": "Where is ORD-78321?", "session_id": "s1"})
    assert r.status_code == 200
    body = r.json()

    # Top level: exactly response + trace.
    assert set(body.keys()) == {"response", "trace"}
    assert isinstance(body["response"], str)

    # Trace: exactly the four mandated fields.
    trace = body["trace"]
    assert set(trace.keys()) == {"trace_id", "session_id", "latency_ms", "tool_calls"}
    assert isinstance(trace["trace_id"], str) and trace["trace_id"].startswith("trc-")
    assert trace["session_id"] == "s1"
    assert isinstance(trace["latency_ms"], int) and trace["latency_ms"] >= 0
    assert isinstance(trace["tool_calls"], list) and len(trace["tool_calls"]) == 1

    # Each tool_call carries our documented audit fields.
    tc = trace["tool_calls"][0]
    assert {"name", "arguments", "status", "latency_ms", "result", "error"} == set(tc.keys())
    assert tc["name"] == "get_order"
    assert tc["status"] == "success"
    assert isinstance(tc["arguments"], dict)


def test_health_contract():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {
        "status": "OK",
        "service": "Project Atlascare",
        "version": "1.0"
    }


def test_index_serves_ui():
    # The demo UI is served at / and must not interfere with the API.
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "AtlasCare" in r.text
