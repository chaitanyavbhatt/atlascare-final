"""
Payments and Refund tools
- Payment Failure rate is used the same as from payment_config.json 
but can be overriden with setting environment variable PAYMENTS_FAILURE_RATE
"""

import os
import random
import secrets
from ..data_store import get_store
from ..exceptions import (
    PaymentGatewayTimeoutError,
    RefundLimitExceededError,
    UnsupportedRefundMethodError,
)

def _failure_rate(config: dict) -> float:
    override = os.environ.get("PAYMENTS_FAILURE_RATE")
    if override is not None:
        try:
            return float(override)
        except ValueError:
            pass
    return float(config.get("behaviour", {}).get("failure_rate", 0.0))


def initiate_refund(order_id: str, amount: float, method: str) -> dict:
    """Initiate a refund. Refuses any amount over the auto-refund cap"""
    config = get_store().payment_config
    limit = config["auto_refund_limit_inr"]
    
    #--HARD GUARDRAIL - must be the first thing that happens if user asks for refund--
    if amount > limit:
        raise RefundLimitExceededError(
            f"Refund of Rs.{amount:,.2f} exceeds the auto-refund limit of "
            f"Rs.{limit:,.2f}. This case will be escalatated to human specialist for approval."
        )
    #---------------------------------------------------------------------------------
    
    if method not in config["supported_methods"]:
        raise UnsupportedRefundMethodError(
            f"Refund method '{method}' is not supported. "
            f"Supported: {', '.join(config['supported_methods'])}."
        )

    if random.random() < _failure_rate(config):
        raise PaymentGatewayTimeoutError(
            config.get("behaviour", {}).get("failure_message", "PAYMENT_GATEWAY_TIMEOUT")
        )

    refund_id = "RFND-" + "".join(secrets.choice("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(8))
    return {
        "refund_id": refund_id,
        "order_id": order_id,
        "amount_inr": round(amount, 2),
        "method": method,
        "status": "initiated",
        "sla_days": config.get("refund_sla_days"),
    }
