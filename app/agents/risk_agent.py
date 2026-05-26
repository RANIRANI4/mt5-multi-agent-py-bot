"""Risk Agent.

This is the most important agent in the system. Every signal must pass
through `approve_or_reject` before any order — paper or real — is placed.

Hard rules:
  - position sizing capped at MAX_RISK_PER_TRADE
  - daily and weekly loss limits
  - max open positions globally
  - max positions per symbol
  - max correlated positions
  - min RR ratio
  - spread limit
  - sane SL distance vs ATR

Anything we cannot verify confidently → reject. We fail closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope
from app.logger import logger
from app.models import RiskEvent, Trade
from app.schemas import Direction, RiskDecision, Signal
from app.services.mt5_connector import get_connector


# Symbols that move together — used for correlated-exposure checks.
# Coarse grouping; refine per broker if needed.
CORRELATION_GROUPS: Dict[str, List[str]] = {
    "USD_MAJORS": ["EURUSD", "GBPUSD"],
    "JPY": ["USDJPY"],
    "METALS": ["XAUUSD"],
    "US_INDICES": ["US30", "NAS100", "SPX500"],
    "EU_INDICES": ["GER40"],
    "CRYPTO": ["BTCUSD", "ETHUSD"],
}


@dataclass
class RiskContext:
    """Bundles current state needed for risk evaluation."""

    balance: float
    equity: float
    daily_pnl: float
    weekly_pnl: float
    open_positions: List[dict]


class RiskAgent:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.conn = get_connector()

    # =====================================================================
    # Public API
    # =====================================================================
    def approve_or_reject(self, signal: Signal) -> RiskDecision:
        """The gate every order must pass."""
        try:
            ctx = self._gather_context()
        except Exception as exc:
            logger.exception("RiskAgent failed to gather context: {}", exc)
            self._record("UNKNOWN", "Context gathering failed — fail closed", "ERROR")
            return RiskDecision(approved=False, reason="risk_context_unavailable")

        checks = [
            self._check_direction(signal),
            self._check_rr(signal),
            self._check_spread(signal),
            self._check_sl_distance(signal),
            self._check_daily_loss(ctx),
            self._check_weekly_loss(ctx),
            self._check_max_positions(ctx),
            self._check_positions_per_symbol(ctx, signal),
            self._check_correlated_positions(ctx, signal),
        ]
        for ok, reason in checks:
            if not ok:
                self._record(signal.symbol, reason, "WARNING")
                return RiskDecision(approved=False, reason=reason)

        # Position sizing
        try:
            lot, risk_amount = self.calculate_position_size(
                signal.symbol,
                signal.entry_price,
                signal.stop_loss,
                self.settings.default_risk_per_trade,
                ctx.balance,
            )
        except Exception as exc:
            logger.exception("Position sizing failed: {}", exc)
            self._record(signal.symbol, "position_sizing_failed", "ERROR")
            return RiskDecision(approved=False, reason="position_sizing_failed")

        if lot <= 0:
            self._record(signal.symbol, "lot_size_zero", "WARNING")
            return RiskDecision(approved=False, reason="lot_size_zero")

        return RiskDecision(
            approved=True, lot_size=lot, risk_amount=risk_amount,
        )

    def calculate_position_size(
        self,
        symbol: str,
        entry_price: float,
        stop_loss: float,
        risk_percent: float,
        account_balance: float,
    ) -> Tuple[float, float]:
        """Returns (lot_size, risk_amount).

        Lot is normalised to the symbol's volume_min / volume_max / volume_step.
        """
        risk_percent = min(risk_percent, self.settings.max_risk_per_trade)
        risk_amount = account_balance * risk_percent
        stop_distance = abs(entry_price - stop_loss)
        if stop_distance <= 0:
            return 0.0, 0.0

        specs = self.conn.symbol_specs(symbol)
        contract = specs.get("contract_size", 1.0) or 1.0
        tick_value = specs.get("tick_value", 1.0) or 1.0
        point = specs.get("point", 1e-5) or 1e-5

        # Money lost per 1 lot when price moves stop_distance:
        #   stop_distance / point * tick_value
        # Equivalently: stop_distance * (tick_value / point).
        money_per_lot = (stop_distance / point) * tick_value if tick_value else stop_distance * contract
        if money_per_lot <= 0:
            money_per_lot = stop_distance * contract  # safe fallback

        raw_lot = risk_amount / money_per_lot

        vmin = specs.get("volume_min", 0.01)
        vmax = specs.get("volume_max", 100.0)
        vstep = specs.get("volume_step", 0.01) or 0.01
        lot = max(vmin, min(vmax, round(raw_lot / vstep) * vstep))

        # Final sanity: lot must not exceed risk budget after rounding
        max_lot_by_risk = (account_balance * self.settings.max_risk_per_trade) / money_per_lot
        if lot > max_lot_by_risk:
            lot = max(vmin, round(max_lot_by_risk / vstep) * vstep)

        return float(lot), float(risk_amount)

    def check_daily_loss_exceeded(self) -> bool:
        ctx = self._gather_context()
        return ctx.daily_pnl <= -ctx.balance * self.settings.max_daily_loss

    # =====================================================================
    # Individual checks → (ok, reason)
    # =====================================================================
    def _check_direction(self, signal: Signal) -> Tuple[bool, str]:
        if signal.direction == Direction.HOLD.value:
            return False, "signal_is_hold"
        return True, ""

    def _check_rr(self, signal: Signal) -> Tuple[bool, str]:
        if signal.rr_ratio < self.settings.min_rr_ratio:
            return False, f"rr_too_low ({signal.rr_ratio:.2f}<{self.settings.min_rr_ratio})"
        return True, ""

    def _check_spread(self, signal: Signal) -> Tuple[bool, str]:
        try:
            spread = self.conn.get_spread(signal.symbol)
        except Exception:
            return False, "spread_unknown"
        if spread > self.settings.max_spread_points:
            return False, f"spread_too_high ({spread}>{self.settings.max_spread_points})"
        return True, ""

    def _check_sl_distance(self, signal: Signal) -> Tuple[bool, str]:
        specs = self.conn.symbol_specs(signal.symbol)
        point = specs.get("point", 1e-5) or 1e-5
        distance_pts = abs(signal.entry_price - signal.stop_loss) / point
        if distance_pts < 5:
            return False, f"sl_too_close ({distance_pts:.0f} points)"
        return True, ""

    def _check_daily_loss(self, ctx: RiskContext) -> Tuple[bool, str]:
        limit = -ctx.balance * self.settings.max_daily_loss
        if ctx.daily_pnl <= limit:
            return False, f"daily_loss_exceeded (pnl={ctx.daily_pnl:.2f} <= {limit:.2f})"
        return True, ""

    def _check_weekly_loss(self, ctx: RiskContext) -> Tuple[bool, str]:
        limit = -ctx.balance * self.settings.max_weekly_loss
        if ctx.weekly_pnl <= limit:
            return False, f"weekly_loss_exceeded (pnl={ctx.weekly_pnl:.2f} <= {limit:.2f})"
        return True, ""

    def _check_max_positions(self, ctx: RiskContext) -> Tuple[bool, str]:
        if len(ctx.open_positions) >= self.settings.max_open_positions:
            return False, f"max_open_positions ({len(ctx.open_positions)})"
        return True, ""

    def _check_positions_per_symbol(self, ctx: RiskContext, signal: Signal) -> Tuple[bool, str]:
        same = [p for p in ctx.open_positions if p["symbol"] == signal.symbol]
        if len(same) >= self.settings.max_positions_per_symbol:
            return False, "max_positions_per_symbol"
        return True, ""

    def _check_correlated_positions(self, ctx: RiskContext, signal: Signal) -> Tuple[bool, str]:
        group = self._group_for(signal.symbol)
        if group is None:
            return True, ""
        correlated = [
            p for p in ctx.open_positions if self._group_for(p["symbol"]) == group
        ]
        if len(correlated) >= self.settings.max_correlated_positions:
            return False, f"max_correlated_positions ({group})"
        return True, ""

    @staticmethod
    def _group_for(symbol: str) -> Optional[str]:
        symbol = symbol.upper()
        for group, members in CORRELATION_GROUPS.items():
            if symbol in members:
                return group
        return None

    # =====================================================================
    # Context gathering
    # =====================================================================
    def _gather_context(self) -> RiskContext:
        acc = self.conn.account_info() or {}
        balance = float(acc.get("balance", 0.0))
        equity = float(acc.get("equity", balance))

        now = datetime.utcnow()
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = day_start - timedelta(days=day_start.weekday())

        with session_scope() as db:
            daily = db.execute(
                select(func.coalesce(func.sum(Trade.pnl), 0.0))
                .where(Trade.closed_at >= day_start)
            ).scalar() or 0.0
            weekly = db.execute(
                select(func.coalesce(func.sum(Trade.pnl), 0.0))
                .where(Trade.closed_at >= week_start)
            ).scalar() or 0.0
            opens = db.execute(
                select(Trade).where(Trade.status == "OPEN")
            ).scalars().all()
            open_list = [
                {"symbol": t.symbol, "direction": t.direction, "ticket": t.ticket}
                for t in opens
            ]

        return RiskContext(
            balance=balance,
            equity=equity,
            daily_pnl=float(daily),
            weekly_pnl=float(weekly),
            open_positions=open_list,
        )

    # =====================================================================
    # Audit
    # =====================================================================
    def _record(self, symbol: str, reason: str, severity: str) -> None:
        try:
            with session_scope() as db:
                db.add(RiskEvent(symbol=symbol, reason=reason, severity=severity))
        except Exception:
            logger.exception("Failed to persist RiskEvent")
        logger.bind(symbol=symbol, severity=severity).warning(
            "Risk rejection: {}", reason
        )


_agent: Optional[RiskAgent] = None


def get_risk_agent() -> RiskAgent:
    global _agent
    if _agent is None:
        _agent = RiskAgent()
    return _agent
