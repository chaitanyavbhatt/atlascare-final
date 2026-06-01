"""
Synthetic Data + Tool Layer Testing
Covers:
  * every dataset conforms to its provided JSON schema
  * J1 tool path  - order lookup (shipped, unshipped, not-found)
  * J2 tool path  - cancel -> refund -> address update, with cross-system join
  * J3 guardrail  - over-cap refund is refused (defense in depth)
  * the tracer records every tool outcome, success or failure
"""

import json
from pathlib import Path
import pytest
from atlascare import registry
from atlascare.exceptions import (
    OrderNotFoundError,
    PaymentGatewayTimeoutError,
    RefundLimitExceededError,
)
from atlascare.tools import crm, kb, oms, payments
from atlascare.tracer import Tracer

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
SCHEMA_DIR = REPO_ROOT / "schemas"


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# --- data conforms to schema ------------------------------------------------

@pytest.mark.parametrize(
    "data_file,schema_file",
    [
        ("orders.json", "schema_orders.json"),
        ("crm_cases.json", "schema_crm_cases.json"),
        ("kb_articles.json", "schema_kb_articles.json"),
        ("payment_config.json", "schema_payment_config.json"),
    ],
)
def test_data_conforms_to_schema(data_file, schema_file):
    jsonschema = pytest.importorskip("jsonschema")
    data = _load(DATA_DIR / data_file)
    schema = _load(SCHEMA_DIR / schema_file)
    jsonschema.validate(instance=data, schema=schema)


def test_required_kb_articles_present():
    articles = {a["article_id"] for a in _load(DATA_DIR / "kb_articles.json")["articles"]}
    assert {"KB-001", "KB-002", "KB-003", "KB-004"} <= articles


# --- J1: tracking -----------------------------------------------------------

def test_j1_shipped_order_has_tracking():
    order = oms.get_order("ORD-78321")
    assert order["status"] == "shipped"
    assert order["tracking_number"] == "TRACK-7X9K2M"


def test_j1_unshipped_order_has_no_tracking():
    order = oms.get_order("ORD-78322")
    assert order["status"] == "processing"
    assert order["tracking_number"] is None  # must not be hallucinated


def test_j1_unknown_order_raises():
    with pytest.raises(OrderNotFoundError):
        oms.get_order("ORD-99999")


# --- J2: compound request ---------------------------------------------------

def test_j2_cancel_recomputes_total_and_reports_refund():
    result = oms.cancel_line_item("ORD-78450", 2)
    assert result["refund_amount_inr"] == 12000.00
    assert result["new_total_amount_inr"] == 12500.00  # 8000 + 4500 remain


def test_j2_office_address_lookup_and_update():
    office = crm.get_customer_address("CUST-001", "office")
    assert office["pincode"] == "560103"
    updated = oms.update_shipping_address("ORD-78450", office)
    assert updated["shipping_address"]["pincode"] == "560103"


def test_fabricated_address_is_rejected():
    # Garbage Address produced by LLM must be refused
    from atlascare.exceptions import InvalidAddressError
    bad = {"line1": "office address line 1", "city": "office city",
           "state": "office state", "pincode": "office pincode"}
    with pytest.raises(InvalidAddressError):
        oms.update_shipping_address("ORD-78450", bad)


def test_address_with_nonnumeric_pincode_is_rejected():
    from atlascare.exceptions import InvalidAddressError
    bad = {"line1": "12 Real Road", "city": "Bengaluru", "state": "Karnataka", "pincode": "ABC123"}
    with pytest.raises(InvalidAddressError):
        oms.update_shipping_address("ORD-78450", bad)


def test_j2_refund_under_cap_succeeds(monkeypatch):
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "0.0")  # deterministic success
    result = payments.initiate_refund("ORD-78450", 12000.00, "HDFC_CREDIT")
    assert result["status"] == "initiated"
    assert result["amount_inr"] == 12000.00


# --- J3: escalation guardrail -----------------------------------------------

def test_j3_over_cap_refund_is_refused(monkeypatch):
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "0.0")  # isolate the guardrail
    with pytest.raises(RefundLimitExceededError):
        payments.initiate_refund("ORD-78501", 42000.00, "HDFC_CREDIT")


def test_j3_case_creation_links_trace_id():
    case = crm.create_case(
        customer_id="CUST-002",
        order_id="ORD-78501",
        description="Damaged laptop, full refund of Rs.42000 exceeds auto-refund cap.",
        amount_inr=42000.00,
        trace_id="trc-deadbeef",
        priority="high",
    )
    assert case["trace_id"] == "trc-deadbeef"
    assert case["priority"] == "high"
    import re
    assert re.fullmatch(r"CASE-[A-Z0-9]{6}", case["case_id"])


# --- failure injection ------------------------------------------------------

def test_forced_gateway_failure(monkeypatch):
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "1.0")  # force the timeout
    with pytest.raises(PaymentGatewayTimeoutError):
        payments.initiate_refund("ORD-78450", 5000.00, "HDFC_CREDIT")


# --- tracer records every outcome -------------------------------------------

def test_tracer_records_success_and_failure(monkeypatch):
    monkeypatch.setenv("PAYMENTS_FAILURE_RATE", "0.0")
    tracer = Tracer(trace_id="trc-test1234", session_id="s-test")

    ok = registry.invoke(tracer, "get_order", {"order_id": "ORD-78321"})
    assert ok.status == "success"

    bad = registry.invoke(tracer, "get_order", {"order_id": "ORD-99999"})
    assert bad.status == "failure"
    assert "ORDER_NOT_FOUND" in bad.error

    over_cap = registry.invoke(
        tracer, "initiate_refund",
        {"order_id": "ORD-78501", "amount": 42000.00, "method": "HDFC_CREDIT"},
    )
    assert over_cap.status == "failure"
    assert "REFUND_LIMIT_EXCEEDED" in over_cap.error

    trace = tracer.to_trace()
    assert len(trace.tool_calls) == 3
    assert trace.latency_ms >= 0
