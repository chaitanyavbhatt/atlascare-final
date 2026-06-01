"""Redact PII (name, email, phone, address) from logs"""

from typing import Any

PII_KEYS = {"email", "phone", "name", "line1", "line2"}
MASK = "[REDACTED]"

def redact(value: Any) -> Any:
    """Return a copy of `value` with PII field values masked."""
    if isinstance(value, dict):
        return {key: (MASK if key.lower() in PII_KEYS else redact(v)) for key, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value
