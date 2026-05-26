"""Market Data Agent — owns MT5 connectivity and candle retrieval."""

from __future__ import annotations

from typing import List, Optional

import pandas as pd

from app.logger import logger
from app.services.market_data_service import MarketDataService
from app.services.mt5_connector import get_connector


class MarketDataAgent:
    def __init__(self) -> None:
        self.conn = get_connector()
        self.svc = MarketDataService(self.conn)

    def connect(self) -> bool:
        return self.conn.connect()

    def disconnect(self) -> None:
        self.conn.disconnect()

    def get_symbols(self) -> List[str]:
        return self.conn.get_symbols()

    def resolve_symbol(self, base_symbol: str) -> Optional[str]:
        return self.conn.resolve_symbol(base_symbol)

    def get_candles(self, symbol: str, timeframe: str, count: int = 300) -> pd.DataFrame:
        df = self.svc.candles(symbol, timeframe, count)
        if df.empty:
            logger.warning("No candles for {} {}", symbol, timeframe)
        return df

    def get_current_tick(self, symbol: str) -> dict:
        return self.svc.tick(symbol)

    def get_spread(self, symbol: str) -> int:
        return self.svc.spread(symbol)

    def is_market_open(self, symbol: str) -> bool:
        return self.svc.is_open(symbol)


_agent: Optional[MarketDataAgent] = None


def get_market_data_agent() -> MarketDataAgent:
    global _agent
    if _agent is None:
        _agent = MarketDataAgent()
    return _agent
