"""AtlasCare Tool registry and LLM Schemas"""

from .tools import crm, kb, oms, payments
from .tracer import Tracer
from .models import ToolCall

# Tool name -> callable
TOOLS = {
    "get_order": oms.get_order,
    "cancel_line_item": oms.cancel_line_item,
    "update_shipping_address": oms.update_shipping_address,
    "get_customer": crm.get_customer,
    "get_customer_cases": crm.get_customer_cases,
    "get_customer_address": crm.get_customer_address,
    "create_case": crm.create_case,
    "search_kb": kb.search_articles,
    "initiate_refund": payments.initiate_refund,
}


def invoke(tracer: Tracer, name: str, arguments: dict) -> ToolCall:
    """Invoke a registered tool"""
    if name not in TOOLS:
        raise KeyError(f"Unknown tool: {name!r}")
    return tracer.record(name, TOOLS[name], arguments)


def schemas_for(allowed: "frozenset[str] | set[str]") -> list:
    """Return schema for allowed tool names"""
    return [s for s in TOOL_SCHEMAS if s["function"]["name"] in allowed]


# OpenAI-compatible function schemas
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Look up an order's status, tracking number, line items, totals and shipping address by order id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "Order id, e.g. ORD-78321"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_line_item",
            "description": "Cancel a single line item on an order that is still 'placed' or 'processing'. Recomputes the order total and returns the refundable amount for the cancelled line.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "line_id": {"type": "integer", "description": "1-indexed line item id to cancel"},
                },
                "required": ["order_id", "line_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_shipping_address",
            "description": "Replace the shipping address on an order that has not yet shipped.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "address": {
                        "type": "object",
                        "description": "Destination address",
                        "properties": {
                            "line1": {"type": "string"},
                            "line2": {"type": "string"},
                            "city": {"type": "string"},
                            "state": {"type": "string"},
                            "pincode": {"type": "string"},
                        },
                        "required": ["line1", "city", "state", "pincode"],
                    },
                },
                "required": ["order_id", "address"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer",
            "description": "Fetch a customer's profile: name, tier, contact details, saved addresses, order ids and preferred refund method.",
            "parameters": {
                "type": "object",
                "properties": {"customer_id": {"type": "string", "description": "e.g. CUST-001"}},
                "required": ["customer_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer_cases",
            "description": "Fetch a customer's interaction history: their prior support/escalation cases, most recent first. Use this to understand a customer's past issues before deciding how to help.",
            "parameters": {
                "type": "object",
                "properties": {"customer_id": {"type": "string", "description": "e.g. CUST-001"}},
                "required": ["customer_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer_address",
            "description": "Fetch one of a customer's saved addresses by label, e.g. 'home' or 'office'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "label": {"type": "string", "description": "Address label, e.g. 'office'"},
                },
                "required": ["customer_id", "label"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_case",
            "description": "Create a CRM escalation case with a structured handoff summary for a human specialist. Use this for refunds above the auto-refund cap or anything requiring human review.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "order_id": {"type": "string"},
                    "description": {"type": "string", "description": "Structured handoff summary for the specialist"},
                    "amount_inr": {"type": "number", "description": "Refund amount if applicable"},
                    "trace_id": {"type": "string", "description": "The current interaction trace id"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                },
                "required": ["customer_id", "order_id", "description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_kb",
            "description": "Search the knowledge base for policy articles (refund threshold, return window, escalation SLA, cancellation rules) by tag.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Tags to search, e.g. ['refund','threshold']",
                    },
                },
                "required": ["tags"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "initiate_refund",
            "description": "Initiate a refund to a payment method. IMPORTANT: amounts over the auto-refund cap (Rs.25,000) are rejected and must be escalated via create_case instead. Only call this for amounts at or under the cap.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "amount": {"type": "number", "description": "Refund amount in INR"},
                    "method": {
                        "type": "string",
                        "enum": ["HDFC_CREDIT", "ICICI_DEBIT", "SBI_NETBANKING", "UPI", "original"],
                    },
                },
                "required": ["order_id", "amount", "method"],
            },
        },
    },
]
