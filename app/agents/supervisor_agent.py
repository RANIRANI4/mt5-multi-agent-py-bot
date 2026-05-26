"""Supervisor Agent.

Owns the main trading loop. Implements:
  - per-symbol gating (resolve, market open, spread filter)
  - circuit breaker on consecutive errors
  - kill switch via DB BotState
  - delegates real-vs-paper to the ExecutionAgent (single source of truth)
"""

from __future__ import annotations

import threading
import time
from typing import Optional

from sqlalchemy import select

from app.agents.execution_agent import get_execution_agent
from app.agents.learning_agent import get_learning_agent
from app.agents.market_data_agent import get_market_data_agent
from app.agents.portfolio_agent import get_portfolio_agent
from app.agents.risk_agent import get_risk_agent
from app.agents.strategy_agent import get_strategy_agent
from app.agents.technical_analysis_agent import get_technical_analysis_agent
from app.config import get_settings
from app.db import session_scope
from app.logger import logger
from app.models import BotState


CIRCUIT_BREAKER_THRESHOLD = 5  # consecutive cycle failures
COOLDOWN_AFTER_BREAK = 300     # seconds


class SupervisorAgent:
    """Runs the agent pipeline in its own thread."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.market = get_market_data_agent()
        self.ta = get_technical_analysis_agent()
        self.strategy = get_strategy_agent()
        self.risk = get_risk_agent()
        self.execution = get_execution_agent()
        self.portfolio = get_portfolio_agent()
        self.learning = get_learning_agent()

        self._thread: Optional[threading.Thread] = None
        self._stop_flag = threading.Event()
        self._consecutive_errors = 0

    # =====================================================================
    # Public control
    # =====================================================================
    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return False
        if not self.market.connect():
            logger.error("Supervisor: cannot connect to MT5.")
            return False
        self._stop_flag.clear()
        self._set_state(running=True, paused=False)
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="Supervisor")
        self._thread.start()
        logger.info("Supervisor started.")
        return True

    def stop(self) -> None:
        self._stop_flag.set()
        self._set_state(running=False, paused=False)
        if self._thread:
            self._thread.join(timeout=10)
        self.market.disconnect()
        logger.info("Supervisor stopped.")

    def pause(self) -> None:
        self._set_state(running=True, paused=True)
        logger.info("Supervisor paused.")

    def resume(self) -> None:
        self._set_state(running=True, paused=False)
        logger.info("Supervisor resumed.")

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # =====================================================================
    # Main loop
    # =====================================================================
    def _run_loop(self) -> None:
        while not self._stop_flag.is_set():
            try:
                if self._is_paused():
                    time.sleep(2)
                    continue

                if self.risk.check_daily_loss_exceeded():
                    logger.warning("Daily loss limit reached — pausing trading.")
                    self.pause()
                    time.sleep(self.settings.bot_interval_seconds)
                    continue

                self._tick()
                self._consecutive_errors = 0  # success → reset breaker
            except Exception as exc:
                self._consecutive_errors += 1
                logger.exception("Supervisor cycle failed: {}", exc)
                if self._consecutive_errors >= CIRCUIT_BREAKER_THRESHOLD:
                    logger.error(
                        "Circuit breaker tripped after {} consecutive errors. "
                        "Pausing for {}s.",
                        self._consecutive_errors, COOLDOWN_AFTER_BREAK,
                    )
                    self.pause()
                    time.sleep(COOLDOWN_AFTER_BREAK)
                    self._consecutive_errors = 0
                    self.resume()
            time.sleep(self.settings.bot_interval_seconds)

    def _tick(self) -> None:
        """One full pipeline cycle across all configured symbols."""
        for base_symbol in self.settings.symbols_list:
            symbol = self.market.resolve_symbol(base_symbol)
            if symbol is None:
                continue
            if not self.market.is_market_open(symbol):
                continue

            spread = self.market.get_spread(symbol)
            if spread > self.settings.max_spread_points:
                logger.debug("Skip {} — spread {} > limit", symbol, spread)
                continue

            df_m15 = self.market.get_candles(symbol, "M15", 300)
            df_h1 = self.market.get_candles(symbol, "H1", 300)
            df_h4 = self.market.get_candles(symbol, "H4", 300)
            if df_m15.empty or df_h1.empty:
                continue

            analysis = self.ta.analyze_multi_timeframe(df_m15, df_h1, df_h4)
            signal = self.strategy.generate_signal(symbol, analysis)
            if signal is None:
                continue

            decision = self.risk.approve_or_reject(signal)
            status = "APPROVED" if decision.approved else f"REJECTED:{decision.reason}"
            self._persist_signal(signal, status)

            if not decision.approved:
                logger.info("Signal rejected on {}: {}", symbol, decision.reason)
                continue

            mode = "REAL" if self.settings.real_trading_unlocked else "PAPER"
            self.execution.place_order(signal, decision, mode=mode)

        # Always update open positions and log cycle
        self.execution.manage_open_positions()
        self.execution.sync_real_positions()
        self.learning.log_cycle()

    def _persist_signal(self, signal, status: str) -> None:
        """Save a generated signal to DB for later inspection."""
        from app.models import Signal as SignalModel  # local to avoid cycles
        try:
            with session_scope() as db:
                db.add(SignalModel(
                    symbol=signal.symbol,
                    timeframe=signal.timeframe,
                    direction=signal.direction,
                    confidence=signal.confidence,
                    entry_price=signal.entry_price,
                    stop_loss=signal.stop_loss,
                    take_profit=signal.take_profit,
                    rr_ratio=signal.rr_ratio,
                    strategy_name=signal.strategy_name,
                    reasons={"items": signal.reasons},
                    status=status,
                ))
        except Exception:
            logger.exception("Failed to persist Signal")

    # =====================================================================
    # State persistence
    # =====================================================================
    def _set_state(self, running: bool, paused: bool) -> None:
        with session_scope() as db:
            row = db.execute(select(BotState).limit(1)).scalar_one_or_none()
            if row is None:
                row = BotState(running=running, paused=paused)
                db.add(row)
            else:
                row.running = running
                row.paused = paused

    def _is_paused(self) -> bool:
        with session_scope() as db:
            row = db.execute(select(BotState).limit(1)).scalar_one_or_none()
            return bool(row and row.paused)


_supervisor: Optional[SupervisorAgent] = None


def get_supervisor() -> SupervisorAgent:
    global _supervisor
    if _supervisor is None:
        _supervisor = SupervisorAgent()
    return _supervisor
