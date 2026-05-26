"""Paper trading service.

Simulates order placement and PnL tracking against current ticks
from the connector. Persists every trade to the DB via SQLAlchemy.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional
from uuid import uuid4

from app.db import session_scope
from app.logger import logger
from app.models import Trade
from app.schemas import Direction, PositionInfo, Signal
from app.services.mt5_connector import MT5Connector, get_connector


class PaperTradingService:
    """In-memory paper-trading book, mirrored to the DB."""

    def __init__(self, connector: Optional[MT5Connector] = None) -> None:
        self.conn = connector or get_connector()
        self._positions: Dict[str, PositionInfo] = {}

    # ---- orders ----
    def place_order(self, signal: Signal, lot_size: float) -> Optional[PositionInfo]:
        direction = Direction(signal.direction)
        if direction == Direction.HOLD:
            return None

        # Use the signal's entry price (it was computed from the same candles
        # the strategy saw, so SL/TP are consistent with it). In production
        # you'd want to add slippage simulation here.
        entry = signal.entry_price
        ticket = f"PAPER-{uuid4().hex[:10]}"

        pos = PositionInfo(
            ticket=ticket,
            symbol=signal.symbol,
            direction=direction,
            lot_size=lot_size,
            entry_price=entry,
            current_price=entry,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit,
            pnl=0.0,
            opened_at=datetime.utcnow(),
            strategy_name=signal.strategy_name,
        )
        self._positions[ticket] = pos

        with session_scope() as db:
            db.add(
                Trade(
                    mode="PAPER",
                    symbol=signal.symbol,
                    direction=direction.value,
                    lot_size=lot_size,
                    entry_price=entry,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.take_profit,
                    status="OPEN",
                    strategy_name=signal.strategy_name,
                    ticket=ticket,
                    opened_at=pos.opened_at,
                )
            )
        logger.info(
            "PAPER {} {} @ {:.5f} sl={:.5f} tp={:.5f} lot={}",
            direction.value, signal.symbol, entry,
            signal.stop_loss, signal.take_profit, lot_size,
        )
        return pos

    def close_position(self, ticket: str, reason: str = "manual") -> Optional[float]:
        pos = self._positions.get(ticket)
        if pos is None:
            return None
        tick = self.conn.get_current_tick(pos.symbol)
        exit_price = tick["bid"] if pos.direction == "BUY" else tick["ask"]
        pnl = self._compute_pnl(pos, exit_price)

        with session_scope() as db:
            trade = db.query(Trade).filter(Trade.ticket == ticket).first()
            if trade:
                trade.exit_price = exit_price
                trade.pnl = pnl
                trade.status = "CLOSED"
                trade.closed_at = datetime.utcnow()

        del self._positions[ticket]
        logger.info(
            "PAPER close {} exit={:.5f} pnl={:.2f} reason={}",
            ticket, exit_price, pnl, reason,
        )
        return pnl

    # ---- position management ----
    def update_positions(self) -> None:
        """Refresh current prices, check SL/TP."""
        to_close: List[tuple[str, str]] = []
        for ticket, pos in self._positions.items():
            tick = self.conn.get_current_tick(pos.symbol)
            pos.current_price = tick["bid"] if pos.direction == "BUY" else tick["ask"]
            pos.pnl = self._compute_pnl(pos, pos.current_price)

            if pos.direction == "BUY":
                if pos.current_price <= pos.stop_loss:
                    to_close.append((ticket, "SL hit"))
                elif pos.current_price >= pos.take_profit:
                    to_close.append((ticket, "TP hit"))
            else:
                if pos.current_price >= pos.stop_loss:
                    to_close.append((ticket, "SL hit"))
                elif pos.current_price <= pos.take_profit:
                    to_close.append((ticket, "TP hit"))

        for ticket, reason in to_close:
            self.close_position(ticket, reason=reason)

    def list_positions(self) -> List[PositionInfo]:
        return list(self._positions.values())

    def positions_for(self, symbol: str) -> List[PositionInfo]:
        return [p for p in self._positions.values() if p.symbol == symbol]

    # ---- helpers ----
    def _compute_pnl(self, pos: PositionInfo, exit_price: float) -> float:
        specs = self.conn.symbol_specs(pos.symbol)
        contract = specs.get("contract_size", 1.0) or 1.0
        sign = 1 if pos.direction == "BUY" else -1
        return (exit_price - pos.entry_price) * sign * pos.lot_size * contract


_paper: Optional[PaperTradingService] = None


def get_paper_service() -> PaperTradingService:
    global _paper
    if _paper is None:
        _paper = PaperTradingService()
    return _paper
