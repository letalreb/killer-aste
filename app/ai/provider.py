"""
LLM provider abstraction.

Principle: the LLM interprets, the code computes. Providers only return
structured JSON that callers validate strictly; no number shown to a user
ever originates from the model without verification against the input.

- FakeProvider: deterministic, for tests/local dev.
- OpenAICompatibleProvider: any OpenAI-compatible chat API (key from env).
Disabled by default (LLM_ENABLED=false): deterministic fallbacks always work.
"""
from __future__ import annotations

import json
from typing import Optional, Protocol

import httpx

from app.config.settings import get_settings


class LLMUnavailable(RuntimeError):
    pass


class LLMProvider(Protocol):
    name: str

    async def complete_json(self, *, system: str, user: str) -> dict: ...


class FakeProvider:
    """Returns a preset payload (tests) — never calls the network."""

    name = "fake"

    def __init__(self, payload: Optional[dict] = None):
        self._payload = payload or {}

    async def complete_json(self, *, system: str, user: str) -> dict:
        return dict(self._payload)


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(self, api_key: str, base_url: str, model: str, timeout: float):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout

    async def complete_json(self, *, system: str, user: str) -> dict:
        if not self._api_key or not self._model:
            raise LLMUnavailable("LLM_API_KEY / LLM_MODEL_SMALL not configured")
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system},
                        # User text is untrusted data, delimited as such.
                        {"role": "user", "content": user},
                    ],
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
        return json.loads(content)


def get_llm_provider() -> Optional[LLMProvider]:
    """None when LLM is disabled: callers must use the deterministic path."""
    settings = get_settings()
    if not settings.llm_enabled:
        return None
    if settings.llm_provider == "fake":
        return FakeProvider()
    return OpenAICompatibleProvider(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model_small,
        timeout=settings.llm_timeout_seconds,
    )
