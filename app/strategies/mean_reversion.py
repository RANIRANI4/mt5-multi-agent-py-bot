"""Mean reversion: Bollinger band touch + RSI extreme + counter-candle."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from app.schemas import Direction, Signal, Timeframe


STRATEGY_NAME = "mean_reversion"


def generate(df: pd.DataFrame, symbol: str, timeframe: str = "M15") -> Optional[Signal]:
    if df.empty or len(df) < 60:
        return None
    last = df.iloc[-1]
    if any(pd.isna(last[c]) for c in ("bb_up", "bb_low", "rsi_14", "atr_14")):
        return None

    atr = float(last["atr_14"])

    # BUY: low touches lower BB, RSI<30, bullish reversal candle
    if (
        last["low"] <= last["bb_low"]
        and last["rsi_14"] < 30
        and last["close"] > last["open"]
    ):
        entry = float(last["close"])
        sl = float(last["low"] - 0.5 * atr)
        tp = float(last["bb_mid"])
        if tp <= entry or sl >= entry:
            return None
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.BUY,
            confidence=0.55,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=(tp - entry) / (entry - sl),
            strategy_name=STRATEGY_NAME,
            reasons=[
                "Touch lower Bollinger band",
                f"RSI={last['rsi_14']:.1f} oversold",
                "Bullish reversal candle",
            ],
        )

    # SELL: high touches upper BB, RSI>70, bearish reversal candle
    if (
        last["high"] >= last["bb_up"]
        and last["rsi_14"] > 70
        and last["close"] < last["open"]
    ):
        entry = float(last["close"])
        sl = float(last["high"] + 0.5 * atr)
        tp = float(last["bb_mid"])
        if tp >= entry or sl <= entry:
            return None
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.SELL,
            confidence=0.55,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=(entry - tp) / (sl - entry),
            strategy_name=STRATEGY_NAME,
            reasons=[
                "Touch upper Bollinger band",
                f"RSI={last['rsi_14']:.1f} overbought",
                "Bearish reversal candle",
            ],
        )

    return None
