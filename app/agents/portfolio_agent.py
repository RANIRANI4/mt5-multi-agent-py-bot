"""Portfolio Agent — account state, exposure, drawdown."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy import func, select

from app.db import session_scope
from app.models import Trade
from app.schemas import AccountState
from app.services.mt5_connector import get_connector
from app.services.paper_trading_service import get_paper_service


class PortfolioAgent:
    def __init__(self) -> None:
        self.conn = get_connector()
        self.paper = get_paper_service()

    def get_account_state(self) -> AccountState:
        info = self.conn.account_info() or {}
        return AccountState(
            balance=float(info.get("balance", 0.0)),
            equity=float(info.get("equity", info.get("balance", 0.0))),
            margin=float(info.get("margin", 0.0)),
            free_margin=float(info.get("free_margin", 0.0)),
            currency=info.get("currency", "USD"),
            leverage=int(info.get("leverage", 100)),
            is_demo=bool(info.get("is_demo", True)),
        )

    def get_open_positions(self) -> List[dict]:
        return [p.model_dump() for p in self.paper.list_positions()]

    def calculate_exposure(self) -> Dict[str, float]:
        exposure: Dict[str, float] = {}
        for p in self.paper.list_positions():
            exposure[p.symbol] = exposure.get(p.symbol, 0.0) + p.lot_size
        return exposure

    def calculate_daily_pnl(self) -> float:
        day_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        with session_scope() as db:
            val = db.execute(
                select(func.coalesce(func.sum(Trade.pnl), 0.0))
                .where(Trade.closed_at >= day_start)
            ).scalar() or 0.0
        return float(val)

    def calculate_drawdown(self, lookback_days: int = 30) -> float:
        """Peak-to-trough drawdown over the last N days, from closed-trade PnLs."""
        since = datetime.utcnow() - timedelta(days=lookback_days)
        with session_scope() as db:
            rows = db.execute(
                select(Trade.pnl, Trade.closed_at)
                .where(Trade.closed_at != None)  # noqa: E711
                .where(Trade.closed_at >= since)
                .order_by(Trade.closed_at)
            ).all()
        equity = 0.0
        peak = 0.0
        max_dd = 0.0
        for pnl, _ in rows:
            equity += float(pnl or 0.0)
            peak = max(peak, equity)
            dd = peak - equity
            max_dd = max(max_dd, dd)
        return max_dd


_agent: Optional[PortfolioAgent] = None


def get_portfolio_agent() -> PortfolioAgent:
    global _agent
    if _agent is None:
        _agent = PortfolioAgent()
    return _agent
