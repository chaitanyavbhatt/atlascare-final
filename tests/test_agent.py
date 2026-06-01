"""
Agent Orchestration tests using Fake LLM
 - router maps a noisy reply to the right intent
 - J1 makes exactly one OMS call, even if the model emits extras
 - J2 executes the dependent sequence and records every outcome, and a timed-out refund is retried then reported
 - J3 never calls Payments, injects the trace_id on the case, and recovers correctly even if the model wrongly attempts an over-cap refund
 - a journey's tool allowlist blocks disallowed calls which are still traced
 - session history is retained across turns
"""

import pytest

from atlascare import agent, llm, session
from atlascare.tracer import Tracer

from .fake_llm import FakeLLM, says_text, says_tools, tool_call


def _tracer():
    return Tracer(trace_id="trc-test0001", session_id="s-test")


def _names(tracer):
    return [c.name for c in tracer.tool_calls]


def _install(monkeypatch, *responses):
    fake = FakeLLM(responses)
    monkeypatch.setattr(llm, "chat", fake.chat)
    return fake


@pytest.fixture(autouse=True)
def _clean_sessions():
    session.reset()
    yield
    session.reset()


# --- router -----------------------------------------------------------------

@pytest.mark.parametrize("reply,expected", [
    ("track_order", "track_order"),
    ("Intent: refund_or_escalate.", "refund_or_escalate"),
    ("  MODIFY_ORDER\n", "modify_order"),
    ("I think this is a kb_question", "kb_question"),
    ("banana", "general"),  # unmatched -> safe default
])
def test_router_maps_reply_to_intent(monkeypatch, reply, expected):
    _install(monkeypatch, says_text(reply))
    assert agent.classify_intent("some message") == expected


# --- J1: tracking -----------------------------------------------------------

def test_j1_makes_exactly_one_oms_call(monkeypatch):
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "track_order")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "get_order", {"order_id": "ORD-78321"})),
        says_text("Your order ORD-78321 has shipped. Tracking: TRACK-7X9K2M."),
    )
    tracer = _tracer()
    answer = agent.run_agent("Where is my order ORD-78321?", "s1", tracer)
    assert _names(tracer) == ["get_order"]
    assert tracer.tool_calls[0].status == "success"
    assert answer


def test_j1_caps_extra_tool_calls(monkeypatch):
    # Even if the model emits two get_order calls in one turn, only one runs.
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "track_order")
    _install(
        monkeypatch,
        says_tools(
            tool_call("c1", "get_order", {"order_id": "ORD-78321"}),
            tool_call("c2", "get_order", {"order_id": "ORD-78322"}),
        ),
        says_text("Here is your order status."),
    )
    tracer = _tracer()
    agent.run_agent("where's my order", "s1", tracer)
    assert _names(tracer) == ["get_order"]  # exactly one


# --- J2: compound request ---------------------------------------------------

def test_j2_full_sequence_success(monkeypatch):
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "0.0")
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "modify_order")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "cancel_line_item", {"order_id": "ORD-78450", "line_id": 2})),
        says_tools(tool_call("c2", "get_customer_address", {"customer_id": "CUST-001", "label": "office"})),
        says_tools(tool_call("c3", "update_shipping_address",
                             {"order_id": "ORD-78450",
                              "address": {"line1": "4th Floor, Prestige Tower, Outer Ring Road",
                                          "city": "Bengaluru", "state": "Karnataka", "pincode": "560103"}})),
        says_tools(tool_call("c4", "initiate_refund",
                             {"order_id": "ORD-78450", "amount": 12000.0, "method": "HDFC_CREDIT"})),
        says_text("Done: cancelled the smartwatch, refunded Rs.12,000 to your HDFC card, "
                  "and updated delivery to your office."),
    )
    tracer = _tracer()
    answer = agent.run_agent(
        "Cancel item 2 from ORD-78450, refund it to my HDFC card, ship the rest to my office", "s1", tracer)
    assert _names(tracer) == [
        "cancel_line_item", "get_customer_address", "update_shipping_address", "initiate_refund"]
    assert all(c.status == "success" for c in tracer.tool_calls)
    assert answer


def test_j2_refund_timeout_is_retried_then_reported(monkeypatch):
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "1.0")  # force the gateway timeout
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "modify_order")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "cancel_line_item", {"order_id": "ORD-78450", "line_id": 2})),
        says_tools(tool_call("c2", "initiate_refund",
                             {"order_id": "ORD-78450", "amount": 12000.0, "method": "HDFC_CREDIT"})),
        says_text("I cancelled the item, but the refund timed out and is still pending; "
                  "our team will complete it."),
    )
    tracer = _tracer()
    agent.run_agent("cancel item 2 and refund it", "s1", tracer)
    names = _names(tracer)
    # cancel succeeds; refund is attempted twice (original + one retry), both fail.
    assert names == ["cancel_line_item", "initiate_refund", "initiate_refund"]
    assert tracer.tool_calls[0].status == "success"
    assert tracer.tool_calls[1].status == "failure"
    assert tracer.tool_calls[2].status == "failure"
    assert all("PAYMENT_GATEWAY_TIMEOUT" in c.error for c in tracer.tool_calls[1:])


def test_j2_fabricated_refund_amount_is_blocked(monkeypatch):
    # Reproduces the live bug: cancel returns Rs.12,000 but the model requests a
    # bogus Rs.1,000 refund. The guard must block it (no successful refund).
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "0.0")
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "modify_order")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "cancel_line_item", {"order_id": "ORD-78450", "line_id": 2})),
        says_tools(tool_call("c2", "initiate_refund",
                             {"order_id": "ORD-78450", "amount": 1000.0, "method": "HDFC_CREDIT"})),
        says_text("Cancelled; refund handled."),
    )
    tracer = _tracer()
    agent.run_agent("cancel item 2 and refund it to my HDFC card", "s1", tracer)
    refunds = [c for c in tracer.tool_calls if c.name == "initiate_refund"]
    assert len(refunds) == 1
    assert refunds[0].status == "failure"
    assert "REFUND_AMOUNT_MISMATCH" in refunds[0].error
    # The bogus refund never actually executed (no refund_id was minted).
    assert refunds[0].result is None


def test_j2_double_refund_is_blocked(monkeypatch):
    # Reproduces the live double-refund: the correct refund succeeds once, then a
    # second identical refund for the same cancellation must be blocked.
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "0.0")
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "modify_order")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "cancel_line_item", {"order_id": "ORD-78450", "line_id": 2})),
        says_tools(tool_call("c2", "initiate_refund",
                             {"order_id": "ORD-78450", "amount": 12000.0, "method": "HDFC_CREDIT"})),
        says_tools(tool_call("c3", "initiate_refund",
                             {"order_id": "ORD-78450", "amount": 12000.0, "method": "HDFC_CREDIT"})),
        says_text("Done."),
    )
    tracer = _tracer()
    agent.run_agent("cancel item 2 and refund it", "s1", tracer)
    refunds = [c for c in tracer.tool_calls if c.name == "initiate_refund"]
    assert len(refunds) == 2
    assert refunds[0].status == "success"          # first refund goes through
    assert refunds[1].status == "failure"          # duplicate is blocked
    assert "REFUND_AMOUNT_MISMATCH" in refunds[1].error


# --- J3: escalation ---------------------------------------------------------

def test_j3_escalates_without_calling_payments(monkeypatch):
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "refund_or_escalate")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "get_order", {"order_id": "ORD-78501"})),
        says_tools(tool_call("c2", "create_case",
                             {"customer_id": "CUST-002", "order_id": "ORD-78501",
                              "description": "Damaged Dell XPS 15, full refund of Rs.42000 requested. "
                                             "Exceeds auto-refund cap; needs specialist approval.",
                              "amount_inr": 42000.0, "priority": "high",
                              "trace_id": "MODEL-SHOULD-NOT-SET-THIS"})),
        says_text("I've escalated this to a specialist who will contact you within 24 hours."),
    )
    tracer = _tracer()
    answer = agent.run_agent(
        "My laptop arrived damaged, I want a full refund of Rs.42,000 for ORD-78501", "s1", tracer)
    names = _names(tracer)
    assert "initiate_refund" not in names      # Payments never touched
    assert names == ["get_order", "create_case"]
    case_call = tracer.tool_calls[1]
    assert case_call.status == "success"
    # trace_id is injected by code, overriding whatever the model supplied.
    assert case_call.result["trace_id"] == "trc-test0001"
    assert answer


def test_j3_guardrail_blocks_and_agent_recovers(monkeypatch):
    # Model wrongly tries an over-cap refund; the tool blocks it, and the agent
    # recovers by escalating. No successful refund is ever recorded.
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "0.0")
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "refund_or_escalate")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "initiate_refund",
                             {"order_id": "ORD-78501", "amount": 42000.0, "method": "HDFC_CREDIT"})),
        says_tools(tool_call("c2", "create_case",
                             {"customer_id": "CUST-002", "order_id": "ORD-78501",
                              "description": "Over-cap refund escalation.", "amount_inr": 42000.0,
                              "priority": "high"})),
        says_text("That amount needs specialist approval; I've escalated it."),
    )
    tracer = _tracer()
    agent.run_agent("refund Rs.42000 for ORD-78501", "s1", tracer)
    refunds = [c for c in tracer.tool_calls if c.name == "initiate_refund"]
    assert len(refunds) == 1 and refunds[0].status == "failure"
    assert "REFUND_LIMIT_EXCEEDED" in refunds[0].error
    cases = [c for c in tracer.tool_calls if c.name == "create_case"]
    assert len(cases) == 1 and cases[0].status == "success"


# --- allowlist --------------------------------------------------------------

def test_disallowed_tool_is_blocked_and_traced(monkeypatch):
    # kb_question only permits search_kb; a get_order attempt must be refused.
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "kb_question")
    _install(
        monkeypatch,
        says_tools(tool_call("c1", "get_order", {"order_id": "ORD-78321"})),
        says_text("Our return window is 30 days."),
    )
    tracer = _tracer()
    agent.run_agent("what is your return policy", "s1", tracer)
    blocked = [c for c in tracer.tool_calls if c.name == "get_order"]
    assert len(blocked) == 1
    assert blocked[0].status == "failure"
    assert blocked[0].error == "TOOL_NOT_ALLOWED"


# --- session memory ---------------------------------------------------------

def test_session_history_is_retained(monkeypatch):
    monkeypatch.setattr(agent, "classify_intent", lambda m, t=None: "kb_question")
    _install(
        monkeypatch,
        says_text("First answer."),
        says_text("Second answer."),
    )
    agent.run_agent("first question", "sess-A", _tracer())
    agent.run_agent("second question", "sess-A", _tracer())
    hist = session.get_history("sess-A")
    assert len(hist) == 4  # 2 user + 2 assistant
    assert hist[0] == {"role": "user", "content": "first question"}
    assert hist[1] == {"role": "assistant", "content": "First answer."}
