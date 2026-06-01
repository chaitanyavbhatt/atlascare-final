"""
AtlasCare structured logging configuration.
Two types of format can be selected via LOG_FORMAT stored in environment variables:
- json: one JSON obj per line
- text: human-readable logs
"""

import json
import logging
import os
from datetime import datetime, timezone

class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # Merge structured fields supplied via extra={"atlas": {...}}
        fields = getattr(record, "atlas", None)                
        if isinstance(fields, dict):
            out.update(fields)
        if record.exc_info:
            out["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str)


class TextLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        # Merge structured fields supplied via extra={"atlas": {...}}
        fields = getattr(record, "atlas", None)                    
        if isinstance(fields, dict):
            extras = " ".join(f"{key}={value}" for key, value in fields.items())
            return f"{base} {extras}"
        return base


def setup_logging() -> None:
    """Configure root logging from env (LOG_LEVEL, LOG_FORMAT)."""
    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    fmt = os.environ.get("LOG_FORMAT", "json").lower()

    handler = logging.StreamHandler()
    if fmt == "text":
        handler.setFormatter(TextLogFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    else:
        handler.setFormatter(JsonLogFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    # Keep the audit stream clean: third-party request logging at WARNING.
    for noisy in ("httpx", "httpcore", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
