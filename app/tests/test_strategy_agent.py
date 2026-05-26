"""Strategy Agent integration test against mock market data."""

from __future__ import annotations

from app.agents.market_data_agent import get_market_data_agent
from app.agents.strategy_agent import get_strategy_agent
from app.agents.technical_analysis_agent import get_technical_analysis_agent


def test_strategy_agent_runs_on_mock_data():
    md = get_market_data_agent()
    md.connect()
    symbol = md.resolve_symbol("EURUSD")
    assert symbol is not None

    df_m15 = md.get_candles(symbol, "M15", 300)
    df_h1 = md.get_candles(symbol, "H1", 300)
    df_h4 = md.get_candles(symbol, "H4", 300)
    assert not df_m15.empty
    assert not df_h1.empty

    ta = get_technical_analysis_agent()
    analysis = ta.analyze_multi_timeframe(df_m15, df_h1, df_h4)
    assert analysis.h1_trend in {"UP", "DOWN", "SIDEWAYS"}

    # The strategy agent might or might not produce a signal — both are fine,
    # as long as it doesn't raise.
    sig = get_strategy_agent().generate_signal(symbol, analysis)
    if sig is not None:
        assert sig.direction in {"BUY", "SELL"}
        assert sig.entry_price > 0
        assert sig.stop_loss > 0
        assert sig.rr_ratio >= 0
