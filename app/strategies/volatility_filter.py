"""Volatility filter: reject signals during extreme low/high regimes."""

from __future__ import annotations

import pandas as pd

from app.services.indicator_service import detect_volatility_regime


def should_block(df: pd.DataFrame) -> bool:
    regime = detect_volatility_regime(df)
    return regime == "LOW"  # too quiet → no edge
