"""Execution Agent safety tests.

These verify that real orders are blocked unless all three locks are
flipped AND the connector reports a real account.
"""

from __future__ import annotations

import pytest

from app.agents.execution_agent import ExecutionAgent
from app.agents.risk_agent import RiskAgent
from app.config import get_settings
from app.schemas import Direction, Signal, Timeframe


def _ok_signal() -> Signal:
    return Signal(
        symbol="EURUSD",
        timeframe=Timeframe.M15,
        direction=Direction.BUY,
        confidence=0.7,
        entry_price=1.1000,
        stop_loss=1.0990,
        take_profit=1.1020,
        rr_ratio=2.0,
        strategy_name="test",
        reasons=[],
    )


def test_execution_defaults_to_paper(monkeypatch):
    # Defaults: all locks off → must place a PAPER order even if asked for REAL.
    agent = ExecutionAgent()
    risk = RiskAgent().approve_or_reject(_ok_signal())
    assert risk.approved
    result = agent.place_order(_ok_signal(), risk, mode="REAL")
    # Should still produce a paper position (not None) — falls back to paper.
    assert result is not None
    assert result.get("ticket", "").startswith("PAPER-")


def test_execution_refuses_when_risk_not_approved():
    agent = ExecutionAgent()
    bad_risk_signal = _ok_signal().model_copy(update={"rr_ratio": 0.5})
    risk = RiskAgent().approve_or_reject(bad_risk_signal)
    assert not risk.approved
    result = agent.place_order(bad_risk_signal, risk, mode="PAPER")
    assert result is None


def test_can_trade_real_requires_all_locks(monkeypatch):
    settings = get_settings()
    agent = ExecutionAgent()
    # Default settings → cannot trade real
    assert not agent._can_trade_real()

    # Even flipping one or two flags shouldn't unlock
    monkeypatch.setattr(settings, "real_trading_enabled", True)
    assert not agent._can_trade_real()
    monkeypatch.setattr(settings, "confirm_real_trading", True)
    assert not agent._can_trade_real()  # still mock mode
