"""News filter — wraps NewsService for use by StrategyAgent."""

from __future__ import annotations

from app.services.news_service import get_news_service


def should_block(symbol: str) -> bool:
    """Returns True when high-impact news is imminent for this symbol."""
    return get_news_service().is_blocked(symbol)
