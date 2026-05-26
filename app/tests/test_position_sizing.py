"""Position sizing edge cases."""

from __future__ import annotations

import pytest

from app.agents.risk_agent import RiskAgent


def test_lot_is_normalised_to_volume_step():
    agent = RiskAgent()
    lot, _ = agent.calculate_position_size("EURUSD", 1.1, 1.099, 0.005, 10000)
    # 0.01 step in mock; lot must be a multiple of 0.01
    assert abs(round(lot / 0.01) * 0.01 - lot) < 1e-9


def test_lot_respects_volume_min():
    agent = RiskAgent()
    # Tiny balance → raw lot below volume_min, must clamp to volume_min
    lot, _ = agent.calculate_position_size("EURUSD", 1.1, 1.0999, 0.001, 1)
    assert lot >= 0.01


@pytest.mark.parametrize("symbol", ["EURUSD", "USDJPY", "XAUUSD", "BTCUSD", "US30"])
def test_position_size_positive_across_assets(symbol):
    agent = RiskAgent()
    lot, amount = agent.calculate_position_size(symbol, 100.0, 99.0, 0.005, 10000)
    assert lot >= 0  # never negative
    assert amount > 0
