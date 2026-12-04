"""LLM client over the OpenAI-compatible /chat/completions API. Used with the local qwen2.5:3b model served by
Ollama (LLM_BASE_URL=http://localhost:11434/v1); the same API also works with OpenAI, Groq or Gemini via .env.

Owner: Ram Prasad M (2025aa05720) - local LLM integration
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from advisor.config import Settings


class LLMError(RuntimeError):
    pass


@dataclass
class LLMReply:
    text: str
    model: str
    latency_ms: float
    prompt_tokens: int | None
    completion_tokens: int | None


class LLMClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    @property
    def enabled(self) -> bool:
        return self.settings.llm_enabled

    def _get(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.settings.llm_api_key, base_url=self.settings.llm_base_url,
                                  timeout=self.settings.llm_timeout_s, max_retries=1)
        return self._client

    def chat(self, messages: list[dict]) -> LLMReply:
        if not self.enabled:
            raise LLMError("LLM disabled: set LLM_PROVIDER and LLM_API_KEY in .env")
        t0 = time.perf_counter()
        try:
            resp = self._get().chat.completions.create(
                model=self.settings.resolved_model, messages=messages, temperature=0.0,
                max_tokens=self.settings.llm_max_tokens,
            )
        except Exception as exc:  # network, auth, rate-limit, timeout ... -> caller falls back to templates
            raise LLMError(f"{type(exc).__name__}: {str(exc)[:200]}") from exc
        text = (resp.choices[0].message.content or "").strip()
        if not text:
            raise LLMError("empty completion")
        usage = getattr(resp, "usage", None)
        return LLMReply(text, self.settings.resolved_model, (time.perf_counter() - t0) * 1000,
                        getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None))
