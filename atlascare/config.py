"""
Atlascare App config
- Loads Groq credentials and model settings from environment variables
- Support choosing separate router and reasoning models OR a single global model override.
"""

import os
from dataclasses import dataclass
from functools import lru_cache

@dataclass(frozen=True)
class Settings:
    groq_api_key: str
    groq_base_url: str
    router_model: str       # instant and light: only for intent routing/classification
    reasoning_model: str    # verstaile and heavy: for planning and response generation
    request_timeout_s: float
    max_retries: int        # Open AI SDK auto-retries transient errors (e.g. 429 rate limits)


@lru_cache
def get_settings() -> Settings:
    #optional override for both models if set
    override = os.environ.get("LLM_MODEL", "").strip() or None
    return Settings(
        groq_api_key=os.environ.get("GROQ_API_KEY", ""),
        groq_base_url=os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        router_model=override or os.environ.get("LLM_ROUTER_MODEL", "llama-3.1-8b-instant"),
        reasoning_model=override or os.environ.get("LLM_REASONING_MODEL", "llama-3.3-70b-versatile"),
        request_timeout_s=float(os.environ.get("LLM_TIMEOUT_S", "30")),
        max_retries=int(os.environ.get("LLM_MAX_RETRIES", "2")),
    )