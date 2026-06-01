"""OMS (Order Management System) tools"""

import copy
import re
from ..data_store import get_store
from ..exceptions import (
    InvalidAddressError,
    LineItemNotFoundError,
    OperationNotAllowedError,
    OrderNotFoundError,
)

# Line items can only be cancelled / addresses changed before dispatch.
MUTABLE_STATUSES = {"placed", "processing"}

# Indian pincodes are exactly 6 digits.
PINCODE_RE = re.compile(r"^\d{6}$")


def _live_order(order_id: str) -> dict:
    order = get_store().find_order(order_id)
    if order is None:
        raise OrderNotFoundError(f"No order found with id {order_id}.")
    return order


def _recompute_total(order: dict) -> None:
    order["total_amount"] = round( sum(i["unit_price"] * i["quantity"] for i in order["items"] if i["status"] == "active"), 2,)


def get_order(order_id: str) -> dict:
    """Return full order detail (status, tracking, items, address)"""
    return copy.deepcopy(_live_order(order_id))


def cancel_line_item(order_id: str, line_id: int) -> dict:
    """Cancels a line item and update the order total"""
    order = _live_order(order_id)
    if order["status"] not in MUTABLE_STATUSES:
        raise OperationNotAllowedError(
            f"Order {order_id} is '{order['status']}'; Order items can no longer be cancelled."
        )
    line = next((i for i in order["items"] if i["line_id"] == line_id), None)
    
    if line is None:
        raise LineItemNotFoundError(f"Order {order_id} has no order item {line_id}.")
    
    if line["status"] == "cancelled":
        raise OperationNotAllowedError(f"Order item {line_id} on {order_id} is already cancelled.")

    line["status"] = "cancelled"
    refund_amount = round(line["unit_price"] * line["quantity"], 2)
    _recompute_total(order)
    return {
        "order_id": order_id,
        "cancelled_line_id": line_id,
        "cancelled_item": line["name"],
        "refund_amount_inr": refund_amount,
        "new_total_amount_inr": order["total_amount"],
        "order_status": order["status"],
    }


def _validate_address(address: dict) -> None:
    """Validate address"""
    required = ("line1", "city", "state", "pincode")
    missing = [f for f in required if not str(address.get(f, "")).strip()]
    if missing:
        raise InvalidAddressError(f"Address is missing required field(s): {', '.join(missing)}.")

    pincode = str(address["pincode"]).strip()
    if not PINCODE_RE.match(pincode):
        raise InvalidAddressError(
            f"Pincode '{pincode}' is invalid; expected a 6-digit Indian pincode. "
            "Use the exact address returned by get_customer_address - do not invent fields."
        )


def update_shipping_address(order_id: str, address: dict) -> dict:
    """Update delivery address for eligible orders"""
    order = _live_order(order_id)
    if order["status"] not in MUTABLE_STATUSES:
        raise OperationNotAllowedError(
            f"Order {order_id} is '{order['status']}'; the shipping address can no longer be changed."
        )
    _validate_address(address)
    new_addr = {
        "line1": address["line1"],
        "city": address["city"],
        "state": address["state"],
        "pincode": address["pincode"],
    }
    if address.get("line2"):
        new_addr["line2"] = address["line2"]
    order["shipping_address"] = new_addr
    return {"order_id": order_id, "shipping_address": new_addr, "order_status": order["status"]}
