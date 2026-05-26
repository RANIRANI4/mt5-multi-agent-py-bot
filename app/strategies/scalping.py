"""Scalping strategy for low timeframes (M5/M15).

Stricter quality bar: alignment with H1 trend is checked by the
StrategyAgent caller. Here we just emit on momentum + low spread.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from app.schemas import Direction, Signal, Timeframe


STRATEGY_NAME = "scalping"


def generate(
    df: pd.DataFrame,
    symbol: str,
    timeframe: str = "M5",
    h1_trend: str = "SIDEWAYS",
) -> Optional[Signal]:
    if df.empty or len(df) < 60:
        return None
    last = df.iloc[-1]
    if any(pd.isna(last[c]) for c in ("ema_20", "atr_14", "rsi_14")):
        return None
    atr = float(last["atr_14"])

    if h1_trend == "UP" and last["close"] > last["ema_20"] and 50 < last["rsi_14"] < 70:
        entry = float(last["close"])
        sl = entry - 1.0 * atr
        tp = entry + 1.5 * atr  # RR=1.5
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.BUY,
            confidence=0.5,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=1.5,
            strategy_name=STRATEGY_NAME,
            reasons=[
                "H1 uptrend",
                "Price above EMA20 on lower TF",
                f"RSI={last['rsi_14']:.1f} momentum",
            ],
        )

    if h1_trend == "DOWN" and last["close"] < last["ema_20"] and 30 < last["rsi_14"] < 50:
        entry = float(last["close"])
        sl = entry + 1.0 * atr
        tp = entry - 1.5 * atr
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.SELL,
            confidence=0.5,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=1.5,
            strategy_name=STRATEGY_NAME,
            reasons=[
                "H1 downtrend",
                "Price below EMA20 on lower TF",
                f"RSI={last['rsi_14']:.1f} momentum",
            ],
        )

    return None
