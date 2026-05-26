"""Strategy Agent — runs all enabled strategies and picks the best signal."""

from __future__ import annotations

from typing import List, Optional

from app.agents.technical_analysis_agent import MultiTFAnalysis
from app.logger import logger
from app.schemas import Direction, Signal
from app.strategies import breakout, mean_reversion, scalping, trend_following
from app.strategies.news_filter import should_block as news_block
from app.strategies.volatility_filter import should_block as vol_block


class StrategyAgent:
    """Generates a single best Signal from multi-TF analysis."""

    def generate_signal(self, symbol: str, analysis: MultiTFAnalysis) -> Optional[Signal]:
        if news_block(symbol):
            logger.info("News filter blocks {}", symbol)
            return None
        if vol_block(analysis.df_m15):
            logger.debug("Volatility too low on {}", symbol)
            return None

        candidates: List[Signal] = []

        # Trend following on M15 (must align with H1)
        if analysis.h1_trend in ("UP", "DOWN"):
            sig = trend_following.generate(analysis.df_m15, symbol, "M15")
            if sig and self._aligned(sig.direction, analysis.h1_trend):
                candidates.append(sig)

        # Breakout on M15
        sig = breakout.generate(analysis.df_m15, symbol, "M15")
        if sig:
            candidates.append(sig)

        # Mean reversion (counter-trend) — only when H1 trend is SIDEWAYS
        if analysis.h1_trend == "SIDEWAYS":
            sig = mean_reversion.generate(analysis.df_m15, symbol, "M15")
            if sig:
                candidates.append(sig)

        # Scalping — gated by aligned H1 trend
        if analysis.h1_trend in ("UP", "DOWN"):
            sig = scalping.generate(
                analysis.df_m15, symbol, "M15", h1_trend=analysis.h1_trend
            )
            if sig and self._aligned(sig.direction, analysis.h1_trend):
                candidates.append(sig)

        if not candidates:
            return None

        # Sort by confidence × RR
        candidates.sort(key=lambda s: s.confidence * s.rr_ratio, reverse=True)
        best = candidates[0]
        logger.info(
            "Best signal: {} {} via {} conf={:.2f} RR={:.2f}",
            best.symbol, best.direction, best.strategy_name,
            best.confidence, best.rr_ratio,
        )
        return best

    @staticmethod
    def _aligned(direction: str, trend: str) -> bool:
        return (direction == Direction.BUY.value and trend == "UP") or (
            direction == Direction.SELL.value and trend == "DOWN"
        )


_agent: Optional[StrategyAgent] = None


def get_strategy_agent() -> StrategyAgent:
    global _agent
    if _agent is None:
        _agent = StrategyAgent()
    return _agent
