"""Breakout strategy: range break with volume + ATR confirmation."""

from __future__ import annotations

from typing import Optional

import pandas as pd

from app.schemas import Direction, Signal, Timeframe


STRATEGY_NAME = "breakout"


def generate(df: pd.DataFrame, symbol: str, timeframe: str = "M15") -> Optional[Signal]:
    if df.empty or len(df) < 60:
        return None
    last = df.iloc[-1]
    if any(pd.isna(last[c]) for c in ("atr_14", "vol_avg_20")):
        return None

    window = df.iloc[-21:-1]  # last 20 bars excluding current
    range_high = window["high"].max()
    range_low = window["low"].min()
    range_size = range_high - range_low
    atr = float(last["atr_14"])

    if range_size < atr:  # range too tight, ignore
        return None

    vol = float(last["volume"])
    vol_avg = float(last["vol_avg_20"])
    if vol < vol_avg * 1.2:  # need volume confirmation
        return None

    # BUY: close breaks above range
    if last["close"] > range_high and last["open"] <= range_high:
        entry = float(last["close"])
        sl = float(range_high - 0.5 * atr)
        tp = entry + (entry - sl) * 2.0
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.BUY,
            confidence=0.6,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=2.0,
            strategy_name=STRATEGY_NAME,
            reasons=[
                f"Break above range {range_high:.5f}",
                f"Volume {vol:.0f} > 1.2*avg {vol_avg:.0f}",
                f"ATR={atr:.5f}",
            ],
        )

    # SELL: close breaks below range
    if last["close"] < range_low and last["open"] >= range_low:
        entry = float(last["close"])
        sl = float(range_low + 0.5 * atr)
        tp = entry - (sl - entry) * 2.0
        return Signal(
            symbol=symbol,
            timeframe=Timeframe(timeframe),
            direction=Direction.SELL,
            confidence=0.6,
            entry_price=entry,
            stop_loss=sl,
            take_profit=tp,
            rr_ratio=2.0,
            strategy_name=STRATEGY_NAME,
            reasons=[
                f"Break below range {range_low:.5f}",
                f"Volume {vol:.0f} > 1.2*avg {vol_avg:.0f}",
                f"ATR={atr:.5f}",
            ],
        )

    return None
