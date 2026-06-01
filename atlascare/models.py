"""Pydantic models for Atlascare API requests and responses."""

from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator

# Guardrails to prevent excessively large requests. Request size limit also helps limit token usage.
MAX_MESSAGE_CHARS = 4000
MAX_SESSION_ID_CHARS = 200

class QueryRequest(BaseModel):
    message: str
    session_id: str

    @field_validator("message")
    @classmethod
    def _check_message(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("message must not be empty")
        if len(v) > MAX_MESSAGE_CHARS:
            raise ValueError(f"message must be at most {MAX_MESSAGE_CHARS} characters")
        return v

    @field_validator("session_id")
    @classmethod
    def _check_session_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("session_id must not be empty")
        if len(v) > MAX_SESSION_ID_CHARS:
            raise ValueError(f"session_id must be at most {MAX_SESSION_ID_CHARS} characters")
        return v


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: str                       # "success" | "failure"
    latency_ms: int = 0
    result: Optional[Any] = None
    error: Optional[str] = None


class Trace(BaseModel):
    trace_id: str
    session_id: str
    latency_ms: int
    tool_calls: list[ToolCall] = Field(default_factory=list)


class QueryResponse(BaseModel):
    response: str
    trace: Trace
