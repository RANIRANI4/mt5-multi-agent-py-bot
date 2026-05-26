"""LLM service stub.

By policy, the LLM NEVER decides a trade. It may only:
  - summarise news,
  - classify impact as low/medium/high,
  - flag macro events.

This file intentionally returns deterministic stubs unless a provider
is wired in. Keep it that way to avoid coupling P&L to a chat model.
"""

from __future__ import annotations

from typing import Literal

Impact = Literal["low", "medium", "high"]


class LLMService:
    def classify_impact(self, headline: str) -> Impact:  # noqa: ARG002
        return "low"

    def summarize(self, text: str, max_words: int = 60) -> str:
        words = text.split()
        return " ".join(words[:max_words])


_llm: LLMService | None = None


def get_llm_service() -> LLMService:
    global _llm
    if _llm is None:
        _llm = LLMService()
    return _llm
