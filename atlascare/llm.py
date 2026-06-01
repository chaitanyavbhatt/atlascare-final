"""Groq client-wrapper"""

from functools import lru_cache
from typing import Any, Optional
from openai import OpenAI
from .config import get_settings

@lru_cache
def _client() -> OpenAI:
    s = get_settings()
    return OpenAI(api_key=s.groq_api_key, base_url=s.groq_base_url, max_retries=s.max_retries)


def model_for(role: str) -> str:
    s = get_settings()
    models = {"router": s.router_model, "reasoning": s.reasoning_model}
    if role not in models:
        raise ValueError(f"Unknown LLM role {role!r}. Expected one of {list(models)}.")
    return models[role]


def chat(
    role: str,
    messages: list[dict[str, Any]],
    tools: Optional[list[dict[str, Any]]] = None,
    tool_choice: Optional[Any] = None,
    temperature: float = 0.0,                           #groq treats 0 as near-zero value internally ~1e-8
):
    """Call the model bound to `role`."""
    s = get_settings()
    kwargs: dict[str, Any] = {
        "model": model_for(role),
        "messages": messages,
        "temperature": temperature,
        "timeout": s.request_timeout_s,
    }
    if tools is not None:
        kwargs["tools"] = tools
        if tool_choice is not None:
            kwargs["tool_choice"] = tool_choice
    return _client().chat.completions.create(**kwargs)
