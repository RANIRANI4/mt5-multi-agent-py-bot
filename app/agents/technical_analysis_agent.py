"""Technical Analysis Agent — produces a multi-timeframe analysis dict."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from app.services.indicator_service import (
    calculate_indicators,
    detect_market_structure,
    detect_support_resistance,
    detect_trend,
    detect_volatility_regime,
)


@dataclass
class MultiTFAnalysis:
    m15: dict
    h1: dict
    h4: dict
    aligned_trend: str  # UP / DOWN / MIXED
    h1_trend: str
    df_m15: pd.DataFrame
    df_h1: pd.DataFrame
    df_h4: pd.DataFrame


def _summarize(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"trend": "UNKNOWN", "volatility": "UNKNOWN", "structure": "UNKNOWN"}
    return {
        "trend": detect_trend(df),
        "volatility": detect_volatility_regime(df),
        "structure": detect_market_structure(df)["structure"],
        "sr": detect_support_resistance(df),
    }


class TechnicalAnalysisAgent:
    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return calculate_indicators(df)

    def detect_trend(self, df: pd.DataFrame) -> str:
        return detect_trend(df)

    def analyze_multi_timeframe(
        self,
        candles_m15: pd.DataFrame,
        candles_h1: pd.DataFrame,
        candles_h4: pd.DataFrame,
    ) -> MultiTFAnalysis:
        m15 = _summarize(candles_m15)
        h1 = _summarize(candles_h1)
        h4 = _summarize(candles_h4)
        trends = {m15["trend"], h1["trend"], h4["trend"]}
        if trends == {"UP"}:
            aligned = "UP"
        elif trends == {"DOWN"}:
            aligned = "DOWN"
        else:
            aligned = "MIXED"
        return MultiTFAnalysis(
            m15=m15, h1=h1, h4=h4,
            aligned_trend=aligned,
            h1_trend=h1["trend"],
            df_m15=candles_m15, df_h1=candles_h1, df_h4=candles_h4,
        )


_agent: Optional[TechnicalAnalysisAgent] = None


def get_technical_analysis_agent() -> TechnicalAnalysisAgent:
    global _agent
    if _agent is None:
        _agent = TechnicalAnalysisAgent()
    return _agent
