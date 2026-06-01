"""Request tracing and tool call outcome audit"""

import copy
import logging
import time
from typing import Any, Callable
from .exceptions import ToolError
from .models import ToolCall, Trace
from .redaction import redact

logger = logging.getLogger("atlascare.trace")

class Tracer:
    def __init__(self, trace_id: str, session_id: str):
        self.trace_id = trace_id
        self.session_id = session_id
        self.tool_calls: list[ToolCall] = []
        self._start = time.perf_counter()
        # LLM calls latency check
        self.llm_ms = 0
        self.llm_calls = 0
        self.llm_call_ms: list[int] = []   # per-call latencies, to spot backoffs

    def add_llm(self, ms: int) -> None:
        """Record time spent in one LLM round-trip"""
        self.llm_ms += ms
        self.llm_calls += 1
        self.llm_call_ms.append(ms)

    def llm_max_ms(self) -> int:
        """Return slowest LLM call latency"""
        return max(self.llm_call_ms) if self.llm_call_ms else 0

    def record(self, name: str, func: Callable[..., Any], arguments: dict) -> ToolCall:
        """Execute tool and record the outcome"""
        started = time.perf_counter()
        result: Any = None
        status = "success"
        error: str | None = None
        try:
            result = func(**arguments)
        #Expected Business Failure Exceptions
        except ToolError as exc:
            status = "failure"
            error = f"{exc.code}: {exc}"
        latency_ms = int((time.perf_counter() - started) * 1000)

        call = ToolCall(
            name=name,
            arguments=arguments,
            status=status,
            latency_ms=latency_ms,
            # Prevent later changes from affecting the recorded trace
            result=copy.deepcopy(result) if result is not None else None,
            error=error,
        )
        self.tool_calls.append(call)
        self._log(call)
        return call

    def _log(self, call: ToolCall) -> None:
        """Emit one structured, PII-redacted audit line per tool outcome"""
        logger.info(
            "tool_call",
            extra={"atlas": {
                "event": "tool_call",
                "trace_id": self.trace_id,
                "session_id": self.session_id,
                "tool": call.name,
                "status": call.status,
                "latency_ms": call.latency_ms,
                "args": redact(call.arguments),
                "error": call.error,
            }},
        )

    def latency_ms(self) -> int:
        return int((time.perf_counter() - self._start) * 1000)

    def record_blocked(self, name: str, arguments: dict, error: str) -> ToolCall:
        """Record a blocked tool call"""
        call = ToolCall(name=name, arguments=arguments, status="failure",
                        latency_ms=0, result=None, error=error)
        self.tool_calls.append(call)
        self._log(call)
        return call

    def to_trace(self) -> Trace:
        return Trace(
            trace_id=self.trace_id,
            session_id=self.session_id,
            latency_ms=self.latency_ms(),
            tool_calls=list(self.tool_calls),
        )
