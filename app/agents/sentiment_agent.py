"""Sentiment Agent stub. Disabled by default (USE_SENTIMENT_AGENT)."""

from __future__ import annotations

from app.config import get_settings


class SentimentAgent:
    def __init__(self) -> None:
        self.enabled = get_settings().use_sentiment_agent

    def score(self, symbol: str) -> float:  # noqa: ARG002
        """Return a sentiment score in [-1, 1]. Stub returns neutral."""
        return 0.0


_agent: SentimentAgent | None = None


def get_sentiment_agent() -> SentimentAgent:
    global _agent
    if _agent is None:
        _agent = SentimentAgent()
    return _agent
