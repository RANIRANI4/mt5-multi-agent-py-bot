"""Market data facade.

Hands enriched DataFrames (with indicators) to upstream agents.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from app.services.indicator_service import calculate_indicators
from app.services.mt5_connector import MT5Connector, get_connector


class MarketDataService:
    def __init__(self, connector: Optional[MT5Connector] = None) -> None:
        self.conn = connector or get_connector()

    def candles(self, symbol: str, timeframe: str, count: int = 300) -> pd.DataFrame:
        df = self.conn.get_candles(symbol, timeframe, count)
        if df.empty:
            return df
        return calculate_indicators(df)

    def tick(self, symbol: str) -> dict:
        return self.conn.get_current_tick(symbol)

    def spread(self, symbol: str) -> int:
        return self.conn.get_spread(symbol)

    def is_open(self, symbol: str) -> bool:
        return self.conn.is_market_open(symbol)
