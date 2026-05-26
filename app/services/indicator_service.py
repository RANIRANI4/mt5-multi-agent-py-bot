"""Indicator calculations.

Implemented in pure NumPy/Pandas so the module has no external TA-lib
dependency. If you want pandas-ta, it's already in requirements.txt.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    tr = pd.concat(
        [
            high - low,
            (high - close.shift()).abs(),
            (low - close.shift()).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.rolling(period).mean()


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    fast_ema = ema(series, fast)
    slow_ema = ema(series, slow)
    macd_line = fast_ema - slow_ema
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "signal": signal_line, "hist": hist})


def bollinger(series: pd.Series, period: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = series.rolling(period).mean()
    std = series.rolling(period).std()
    return pd.DataFrame({"bb_mid": mid, "bb_up": mid + k * std, "bb_low": mid - k * std})


def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Attach the standard indicator set to a candle DataFrame.

    Expects columns: open, high, low, close, tick_volume (or volume).
    """
    if df.empty:
        return df

    out = df.copy()
    if "volume" not in out.columns and "tick_volume" in out.columns:
        out["volume"] = out["tick_volume"]

    out["ema_20"] = ema(out["close"], 20)
    out["ema_50"] = ema(out["close"], 50)
    out["ema_200"] = ema(out["close"], 200)
    out["rsi_14"] = rsi(out["close"], 14)
    out["atr_14"] = atr(out, 14)

    macd_df = macd(out["close"])
    out[["macd", "macd_signal", "macd_hist"]] = macd_df.values

    bb = bollinger(out["close"])
    out[["bb_mid", "bb_up", "bb_low"]] = bb.values

    out["vol_avg_20"] = out["volume"].rolling(20).mean()
    return out


def detect_trend(df: pd.DataFrame) -> str:
    """Return UP / DOWN / SIDEWAYS based on EMA stack and slope."""
    if df.empty or "ema_200" not in df.columns:
        return "SIDEWAYS"
    last = df.iloc[-1]
    if any(pd.isna([last["ema_20"], last["ema_50"], last["ema_200"]])):
        return "SIDEWAYS"
    if last["close"] > last["ema_200"] and last["ema_20"] > last["ema_50"]:
        return "UP"
    if last["close"] < last["ema_200"] and last["ema_20"] < last["ema_50"]:
        return "DOWN"
    return "SIDEWAYS"


def detect_support_resistance(df: pd.DataFrame, window: int = 20) -> dict:
    """Naive S/R via recent swing highs and lows."""
    if df.empty or len(df) < window:
        return {"support": None, "resistance": None}
    recent = df.tail(window)
    return {"support": float(recent["low"].min()), "resistance": float(recent["high"].max())}


def detect_volatility_regime(df: pd.DataFrame) -> str:
    """LOW / NORMAL / HIGH based on ATR percentile of last 100 bars."""
    if df.empty or "atr_14" not in df.columns:
        return "NORMAL"
    atrs = df["atr_14"].dropna().tail(100)
    if len(atrs) < 20:
        return "NORMAL"
    current = atrs.iloc[-1]
    p25, p75 = atrs.quantile(0.25), atrs.quantile(0.75)
    if current < p25:
        return "LOW"
    if current > p75:
        return "HIGH"
    return "NORMAL"


def detect_market_structure(df: pd.DataFrame, lookback: int = 50) -> dict:
    """Higher-highs / higher-lows or lower-highs / lower-lows detection."""
    if df.empty or len(df) < lookback:
        return {"structure": "UNKNOWN"}
    recent = df.tail(lookback)
    mid = len(recent) // 2
    first_half, second_half = recent.iloc[:mid], recent.iloc[mid:]
    hh = second_half["high"].max() > first_half["high"].max()
    hl = second_half["low"].min() > first_half["low"].min()
    lh = second_half["high"].max() < first_half["high"].max()
    ll = second_half["low"].min() < first_half["low"].min()
    if hh and hl:
        return {"structure": "BULLISH"}
    if lh and ll:
        return {"structure": "BEARISH"}
    return {"structure": "RANGE"}
