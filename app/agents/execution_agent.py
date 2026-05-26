"""Execution Agent.

Default mode: PAPER. Real orders are blocked unless ALL of:
  - Settings.real_trading_enabled
  - Settings.confirm_real_trading
  - Settings.mt5_account_mode == "real"
  - the broker account itself reports trade_mode == REAL
  - the connector is not in mock mode
  - the signal carries an approved RiskDecision

If any check fails, we degrade gracefully to paper, log a high-severity
warning, and persist a RiskEvent. We never silently switch to real.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.config import get_settings
from app.db import session_scope
from app.logger import logger
from app.models import RiskEvent
from app.schemas import RiskDecision, Signal
from app.services.mt5_connector import get_connector
from app.services.paper_trading_service import get_paper_service


class ExecutionAgent:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.conn = get_connector()
        self.paper = get_paper_service()

    # =====================================================================
    # The single entry point for placing an order.
    # =====================================================================
    def place_order(
        self,
        signal: Signal,
        risk: RiskDecision,
        mode: str = "PAPER",
    ) -> Optional[dict]:
        if not risk.approved:
            logger.warning("Refusing to place order: risk not approved.")
            return None
        if risk.lot_size <= 0:
            logger.warning("Refusing to place order: lot size is zero.")
            return None

        mode = mode.upper()
        if mode == "REAL":
            if not self._can_trade_real():
                logger.error(
                    "REAL trading requested but safety locks are NOT satisfied. "
                    "Falling back to PAPER and recording a risk event."
                )
                self._record_risk_event(
                    signal.symbol,
                    "Real trade attempted with locks not satisfied",
                    "CRITICAL",
                )
                mode = "PAPER"

        if mode == "PAPER":
            pos = self.paper.place_order(signal, lot_size=risk.lot_size)
            return pos.model_dump() if pos else None

        # mode == "REAL" and all locks pass
        return self._place_real_order(signal, risk)

    # ---- position management ----
    def close_position(self, ticket: str) -> Optional[float]:
        # Try paper first; if not found we'd query MT5 in real mode (not yet wired).
        return self.paper.close_position(ticket)

    def modify_sl_tp(self, ticket: str, sl: float, tp: float) -> bool:
        # Paper-only for now; real implementation calls mt5.order_send with TRADE_ACTION_SLTP.
        for pos in self.paper.list_positions():
            if pos.ticket == ticket:
                pos.stop_loss = sl
                pos.take_profit = tp
                return True
        return False

    def move_to_break_even(self, ticket: str) -> bool:
        for pos in self.paper.list_positions():
            if pos.ticket == ticket:
                pos.stop_loss = pos.entry_price
                return True
        return False

    def manage_open_positions(self) -> None:
        self.paper.update_positions()

    # =====================================================================
    # Safety
    # =====================================================================
    def _can_trade_real(self) -> bool:
        """All five conditions must hold."""
        if not self.settings.real_trading_unlocked:
            return False
        if self.conn.is_mock:
            logger.error("Connector is in MOCK mode — real trading impossible.")
            return False
        if not self.conn.is_real_account:
            logger.error(
                "MT5 reports the connected account is NOT real — refusing real order."
            )
            return False
        return True

    def _place_real_order(self, signal: Signal, risk: RiskDecision) -> Optional[dict]:
        """Real MT5 order placement.

        Persists the trade to the `trades` table with mode='REAL' on success.
        Errors are logged but never raised — the supervisor must keep running.
        """
        try:
            import MetaTrader5 as mt5  # noqa: WPS433 — local import on purpose
        except Exception as exc:
            logger.error("MetaTrader5 import failed at real-order time: {}", exc)
            return None

        order_type = mt5.ORDER_TYPE_BUY if signal.direction == "BUY" else mt5.ORDER_TYPE_SELL
        tick = self.conn.get_current_tick(signal.symbol)
        price = tick["ask"] if signal.direction == "BUY" else tick["bid"]

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": signal.symbol,
            "volume": risk.lot_size,
            "type": order_type,
            "price": price,
            "sl": signal.stop_loss,
            "tp": signal.take_profit,
            "deviation": self.settings.max_slippage_points,
            "magic": 20260526,
            "comment": f"bot:{signal.strategy_name}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(
                "REAL order_send failed: retcode={} comment={}",
                getattr(result, "retcode", None),
                getattr(result, "comment", None),
            )
            return None

        ticket = str(result.order)
        logger.warning(
            "REAL order placed: ticket={} {} {} lot={}",
            ticket, signal.direction, signal.symbol, risk.lot_size,
        )

        # Persist to DB with mode=REAL
        try:
            from app.models import Trade  # local to avoid cycles
            with session_scope() as db:
                db.add(Trade(
                    mode="REAL",
                    symbol=signal.symbol,
                    direction=signal.direction,
                    lot_size=risk.lot_size,
                    entry_price=price,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.take_profit,
                    status="OPEN",
                    strategy_name=signal.strategy_name,
                    ticket=ticket,
                    opened_at=datetime.utcnow(),
                ))
        except Exception:
            logger.exception("REAL order placed but failed to persist Trade row.")

        return {"ticket": ticket, "price": price, "lot": risk.lot_size}

    def sync_real_positions(self) -> None:
        """Reconcile DB with MT5 reality.

        For every open REAL trade in our DB, ask MT5 whether the position
        still exists. If not, fetch the deal history to close the row
        with the actual exit price and PnL.

        Safe to call on any cycle: it's a no-op outside real trading.
        """
        if self.conn.is_mock or not self.conn.is_real_account:
            return
        try:
            import MetaTrader5 as mt5  # noqa: WPS433
        except Exception:
            return

        try:
            from app.models import Trade  # local to avoid cycles
            with session_scope() as db:
                open_reals = (
                    db.query(Trade)
                    .filter(Trade.mode == "REAL", Trade.status == "OPEN")
                    .all()
                )
                if not open_reals:
                    return

                # Snapshot of currently-open MT5 positions, keyed by ticket
                positions = mt5.positions_get() or []
                live_tickets = {str(p.ticket) for p in positions}

                for trade in open_reals:
                    if trade.ticket in live_tickets:
                        continue  # still open, nothing to do
                    # Position closed on broker side — fetch the closing deal
                    deals = mt5.history_deals_get(position=int(trade.ticket)) or []
                    closing = [d for d in deals if d.entry == mt5.DEAL_ENTRY_OUT]
                    if not closing:
                        continue
                    last = closing[-1]
                    trade.exit_price = float(last.price)
                    trade.pnl = float(last.profit)
                    trade.status = "CLOSED"
                    trade.closed_at = datetime.utcnow()
                    logger.info(
                        "Synced REAL close: ticket={} exit={:.5f} pnl={:.2f}",
                        trade.ticket, trade.exit_price, trade.pnl,
                    )
        except Exception:
            logger.exception("sync_real_positions failed")

    def _record_risk_event(self, symbol: str, reason: str, severity: str) -> None:
        try:
            with session_scope() as db:
                db.add(RiskEvent(symbol=symbol, reason=reason, severity=severity))
        except Exception:
            logger.exception("Failed to persist RiskEvent in execution agent")


_agent: Optional[ExecutionAgent] = None


def get_execution_agent() -> ExecutionAgent:
    global _agent
    if _agent is None:
        _agent = ExecutionAgent()
    return _agent
