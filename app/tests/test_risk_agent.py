"""Risk Agent tests — the most critical checks."""

from __future__ import annotations

import pytest

from app.agents.risk_agent import RiskAgent
from app.schemas import Direction, Signal, Timeframe


def _signal(direction=Direction.BUY, rr=2.0, sl_distance=0.001) -> Signal:
    entry = 1.1000
    sl = entry - sl_distance if direction == Direction.BUY else entry + sl_distance
    tp = entry + sl_distance * rr if direction == Direction.BUY else entry - sl_distance * rr
    return Signal(
        symbol="EURUSD",
        timeframe=Timeframe.M15,
        direction=direction,
        confidence=0.7,
        entry_price=entry,
        stop_loss=sl,
        take_profit=tp,
        rr_ratio=rr,
        strategy_name="test",
        reasons=[],
    )


def test_risk_rejects_low_rr():
    agent = RiskAgent()
    decision = agent.approve_or_reject(_signal(rr=1.0))
    assert not decision.approved
    assert "rr" in decision.reason


def test_risk_rejects_hold():
    agent = RiskAgent()
    sig = _signal()
    sig = sig.model_copy(update={"direction": Direction.HOLD.value})
    decision = agent.approve_or_reject(sig)
    assert not decision.approved


def test_risk_accepts_good_signal():
    agent = RiskAgent()
    decision = agent.approve_or_reject(_signal())
    assert decision.approved, decision.reason
    assert decision.lot_size > 0


def test_position_size_zero_when_no_stop_distance():
    agent = RiskAgent()
    lot, _ = agent.calculate_position_size("EURUSD", 1.1, 1.1, 0.005, 10000)
    assert lot == 0.0


def test_position_size_caps_at_max_risk():
    agent = RiskAgent()
    # Request 50% risk per trade — must be silently capped to MAX_RISK_PER_TRADE
    lot_big, amount_big = agent.calculate_position_size("EURUSD", 1.1, 1.099, 0.5, 10000)
    lot_safe, amount_safe = agent.calculate_position_size("EURUSD", 1.1, 1.099, 0.005, 10000)
    assert amount_big <= 10000 * 0.01 + 1e-6  # capped to 1% (MAX_RISK_PER_TRADE)
    assert lot_big >= lot_safe
