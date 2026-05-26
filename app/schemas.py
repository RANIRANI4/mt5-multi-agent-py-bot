"""Pydantic schemas. The Signal schema is the canonical contract
between Strategy Agent → Risk Agent → Execution Agent.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Direction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class Timeframe(str, Enum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"


class Signal(BaseModel):
    """A trading signal emitted by the Strategy Agent."""

    model_config = ConfigDict(use_enum_values=True)

    symbol: str
    timeframe: Timeframe
    direction: Direction
    confidence: float = Field(ge=0.0, le=1.0)
    entry_price: float = Field(gt=0)
    stop_loss: float = Field(ge=0)
    take_profit: float = Field(ge=0)
    rr_ratio: float = Field(ge=0)
    strategy_name: str
    reasons: List[str] = Field(default_factory=list)
    invalidation_reason: Optional[str] = None

    @field_validator("symbol")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


class RiskDecision(BaseModel):
    """Outcome of a Risk Agent evaluation."""

    approved: bool
    reason: Optional[str] = None
    lot_size: float = 0.0
    risk_amount: float = 0.0


class Candle(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    spread: float = 0.0


class AccountState(BaseModel):
    balance: float
    equity: float
    margin: float = 0.0
    free_margin: float = 0.0
    currency: str = "USD"
    leverage: int = 100
    is_demo: bool = True


class PositionInfo(BaseModel):
    ticket: str
    symbol: str
    direction: Direction
    lot_size: float
    entry_price: float
    current_price: float
    stop_loss: float
    take_profit: float
    pnl: float
    opened_at: datetime
    strategy_name: Optional[str] = None


class BacktestRequest(BaseModel):
    symbol: str
    timeframe: Timeframe = Timeframe.M15
    strategy: str = "trend_following"
    start_date: str
    end_date: str
    initial_balance: float = 10000.0
    risk_per_trade: float = 0.005


class BacktestResult(BaseModel):
    symbol: str
    timeframe: str
    strategy: str
    start_date: str
    end_date: str
    initial_balance: float
    final_balance: float
    total_trades: int
    wins: int
    losses: int
    winrate: float
    profit_factor: float
    max_drawdown: float
    expectancy: float
    pnl: float
