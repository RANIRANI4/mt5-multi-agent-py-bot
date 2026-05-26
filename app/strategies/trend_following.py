"""Trend-following strategy: pullback to EMA20/EMA50 inside a trend."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from app.schemas import Direction, Signal, Timeframe


STRATEGY_NAME = "trend_following"


def generate(df: pd.DataFrame, symbol: str, timeframe: str = "M15") -> Optional[Signal]:
    if df.empty or len(df) < 210:
        return None
    last = df.iloc[-1]
    prev = df.iloc[-2]
    required = ["ema_20", "ema_50", "ema_200", "rsi_14", "atr_14"]
    if any(pd.isna(last[c]) for c in required):
        return None

    atr = float(last["atr_14"])
    reasons = []

    # BUY conditions
    if (
        last["close"] > last["ema_200"]
        and last["ema_20"] > last["ema_50"]
        and 45 <= last["rsi_14"] <= 70
        and last["low"] <= max(last["ema_20"], last["ema_50"]) * 1.001  # pulled back near EMAs
        and last["close"] > last["open"]                                # bullish candle
        and prev["close"] < last["close"]                               # momentum
    ):
        entry = float(last["close"])
        sl = entry - 1.5 * atr
        tp = entry + 3.0 * atr
        reasons += [
            "Price above EMA200",
            "EMA20 > EMA50",
            f"RSI={last['rsi_14']:.1f} in trend band",
            "Pullback to EMAs with bullish confirmation",
        ]
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.BUY,
            confidence=0.65,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=(tp - entry) / (entry - sl) if entry > sl else 0,
            strategy_name=STRATEGY_NAME,
            reasons=reasons,
        )

    # SELL conditions
    if (
        last["close"] < last["ema_200"]
        and last["ema_20"] < last["ema_50"]
        and 30 <= last["rsi_14"] <= 55
        and last["high"] >= min(last["ema_20"], last["ema_50"]) * 0.999
        and last["close"] < last["open"]
        and prev["close"] > last["close"]
    ):
        entry = float(last["close"])
        sl = entry + 1.5 * atr
        tp = entry - 3.0 * atr
        reasons += [
            "Price below EMA200",
            "EMA20 < EMA50",
            f"RSI={last['rsi_14']:.1f} in bearish band",
            "Pullback to EMAs with bearish confirmation",
        ]
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.SELL,
            confidence=0.65,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=(entry - tp) / (sl - entry) if sl > entry else 0,
            strategy_name=STRATEGY_NAME,
            reasons=reasons,
        )

    return None
