"""Test for PII redaction and Sructured JSON Logging"""

import json
import logging
from atlascare.logging_config import JsonLogFormatter
from atlascare.redaction import redact
from atlascare.tracer import Tracer
from atlascare import registry


# --- redaction --------------------------------------------------------------

def test_redact_masks_pii_keys_and_preserves_structure():
    customer = {
        "customer_id": "CUST-001",
        "name": "Priya Sharma",
        "email": "priya.sharma@email.com",
        "phone": "+91-9876543210",
        "tier": "gold",
        "addresses": [
            {"label": "office", "line1": "4th Floor, Prestige Tower",
             "city": "Bengaluru", "state": "Karnataka", "pincode": "560103"},
        ],
    }
    out = redact(customer)
    # PII masked...
    assert out["name"] == "[REDACTED]"
    assert out["email"] == "[REDACTED]"
    assert out["phone"] == "[REDACTED]"
    assert out["addresses"][0]["line1"] == "[REDACTED]"
    # ...non-PII preserved.
    assert out["customer_id"] == "CUST-001"
    assert out["tier"] == "gold"
    assert out["addresses"][0]["city"] == "Bengaluru"
    assert out["addresses"][0]["pincode"] == "560103"
    # original is untouched (redact returns a copy)
    assert customer["email"] == "priya.sharma@email.com"


# --- JSON formatter ---------------------------------------------------------

def test_json_formatter_emits_valid_json_with_fields():
    fmt = JsonLogFormatter()
    rec = logging.LogRecord("atlascare.trace", logging.INFO, __file__, 1, "tool_call", None, None)
    rec.atlas = {"event": "tool_call", "trace_id": "trc-abc", "tool": "get_order", "status": "success"}
    parsed = json.loads(fmt.format(rec))
    assert parsed["level"] == "INFO"
    assert parsed["event"] == "tool_call"
    assert parsed["trace_id"] == "trc-abc"
    assert parsed["tool"] == "get_order"


# --- the security guarantee: no PII in logs ---------------------------------

def test_customer_pii_never_appears_in_logs(caplog):
    # get_customer returns real PII; the audit log must not contain it
    with caplog.at_level(logging.INFO, logger="atlascare.trace"):
        tracer = Tracer(trace_id="trc-pii0001", session_id="s-pii")
        registry.invoke(tracer, "get_customer", {"customer_id": "CUST-001"})

    # Format every captured record exactly as it would be written to the stream
    fmt = JsonLogFormatter()

    #Combine all captured logs records
    blob = "\n".join(fmt.format(r) for r in caplog.records)

    assert "priya.sharma@email.com" not in blob   # email
    assert "9876543210" not in blob                # phone
    assert "Priya Sharma" not in blob              # name
    # but the audit event itself is present and useful
    assert "tool_call" in blob
    assert "trc-pii0001" in blob
    assert "get_customer" in blob


def test_tool_call_args_are_redacted_in_logs(caplog):
    # An address update carries street-level PII in its arguments
    with caplog.at_level(logging.INFO, logger="atlascare.trace"):
        tracer = Tracer(trace_id="trc-pii0002", session_id="s-pii")
        registry.invoke(tracer, "cancel_line_item", {"order_id": "ORD-78450", "line_id": 2})
        registry.invoke(tracer, "update_shipping_address", {
            "order_id": "ORD-78450",
            "address": {"line1": "4th Floor, Prestige Tower, Outer Ring Road",
                        "city": "Bengaluru", "state": "Karnataka", "pincode": "560103"},
        })
    fmt = JsonLogFormatter()
    blob = "\n".join(fmt.format(r) for r in caplog.records)
    assert "Prestige Tower" not in blob   # street line redacted in the logged args
    assert "560103" in blob               # coarse pincode kept for debugging
