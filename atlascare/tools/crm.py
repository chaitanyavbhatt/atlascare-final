"""CRM tools"""

import copy
import secrets
import string
from datetime import datetime, timezone
from ..data_store import get_store
from ..exceptions import AddressNotFoundError, CustomerNotFoundError

_CASE_ALPHABET = string.ascii_uppercase + string.digits
_VALID_PRIORITIES = {"low", "medium", "high"}


def _live_customer(customer_id: str) -> dict:
    customer = get_store().find_customer(customer_id)
    if customer is None:
        raise CustomerNotFoundError(f"No customer found with id {customer_id}.")
    return customer


def _new_case_id() -> str:
    return "CASE-" + "".join(secrets.choice(_CASE_ALPHABET) for _ in range(6))


def get_customer(customer_id: str) -> dict:
    """Return the customer profile (tier, contact, saved addresses, orders)"""
    return copy.deepcopy(_live_customer(customer_id))


def get_customer_cases(customer_id: str) -> list[dict]:
    """Return the CRM cases for customer, sorted by newest first"""
    _live_customer(customer_id)  # validate the customer exists
    cases = [c for c in get_store().cases if c["customer_id"] == customer_id]
    #Show most recent cases first
    cases.sort(key=lambda c: c.get("created_at", ""), reverse=True)
    return copy.deepcopy(cases)


def get_customer_address(customer_id: str, label: str) -> dict:
    """Return a saved address by label (e.g. 'home', 'office')"""
    customer = _live_customer(customer_id)
    for addr in customer.get("addresses", []):
        if addr["label"].lower() == label.lower():
            return copy.deepcopy(addr)
    raise AddressNotFoundError(
        f"Customer {customer_id} has no saved address labelled '{label}'."
    )


def create_case(
    customer_id: str,
    order_id: str,
    description: str,
    amount_inr: float | None = None,
    trace_id: str | None = None,
    priority: str = "high",
) -> dict:
    """Create a CRM escalation case with a structured handoff summary."""
    _live_customer(customer_id)  # defensive: ensure the customer exists
    if priority not in _VALID_PRIORITIES:
        priority = "high"
    case = {
        "case_id": _new_case_id(),
        "customer_id": customer_id,
        "order_id": order_id,
        "status": "open",
        "priority": priority,
        "description": description,
        "amount_inr": amount_inr,
        "trace_id": trace_id,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    #Persist case in the in-memory datastore
    get_store().cases.append(case)
    return copy.deepcopy(case)
