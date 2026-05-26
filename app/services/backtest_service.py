"""Simple backtester.

Loads candles from the connector (real MT5 history or mock),
walks the data bar-by-bar, applies a strategy, and tracks PnL.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable, List, Optional

import pandas as pd

from app.logger import logger
from app.schemas import BacktestRequest, BacktestResult, Direction, Signal, Timeframe
from app.services.indicator_service import calculate_indicators
from app.services.mt5_connector import get_connector


def _max_drawdown(equity: List[float]) -> float:
    peak = equity[0] if equity else 0
    max_dd = 0.0
    for e in equity:
        peak = max(peak, e)
        dd = (peak - e) / peak if peak else 0
        max_dd = max(max_dd, dd)
    return max_dd


def run_backtest(
    req: BacktestRequest,
    strategy_fn: Callable[[pd.DataFrame, str], Optional[Signal]],
) -> BacktestResult:
    """Run a backtest of a strategy callable on a single symbol."""
    conn = get_connector()
    resolved = conn.resolve_symbol(req.symbol)
    if resolved is None:
        raise ValueError(f"Symbol {req.symbol} could not be resolved.")

    df = conn.get_candles(resolved, req.timeframe.value, count=5000)
    if df.empty:
        raise ValueError("No candles returned.")

    df = calculate_indicators(df)

    start = datetime.fromisoformat(req.start_date)
    end = datetime.fromisoformat(req.end_date)
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_convert(None)
    df = df[(df["time"] >= start) & (df["time"] <= end)].reset_index(drop=True)
    if df.empty:
        raise ValueError("No candles in the requested date range.")

    balance = req.initial_balance
    equity_curve: List[float] = [balance]
    wins = losses = 0
    gross_win = gross_loss = 0.0

    open_signal: Optional[Signal] = None
    open_lots = 0.0

    specs = conn.symbol_specs(resolved)
    contract = specs.get("contract_size", 1.0) or 1.0

    for i in range(200, len(df)):
        window = df.iloc[: i + 1]
        candle = df.iloc[i]

        # Manage open position first
        if open_signal is not None:
            high, low = candle["high"], candle["low"]
            if open_signal.direction == Direction.BUY.value:
                if low <= open_signal.stop_loss:
                    pnl = (open_signal.stop_loss - open_signal.entry_price) * open_lots * contract
                    balance += pnl
                    losses += 1
                    gross_loss += abs(pnl)
                    open_signal = None
                elif high >= open_signal.take_profit:
                    pnl = (open_signal.take_profit - open_signal.entry_price) * open_lots * contract
                    balance += pnl
                    wins += 1
                    gross_win += pnl
                    open_signal = None
            else:  # SELL
                if high >= open_signal.stop_loss:
                    pnl = (open_signal.entry_price - open_signal.stop_loss) * open_lots * contract
                    balance += pnl
                    losses += 1
                    gross_loss += abs(pnl)
                    open_signal = None
                elif low <= open_signal.take_profit:
                    pnl = (open_signal.entry_price - open_signal.take_profit) * open_lots * contract
                    balance += pnl
                    wins += 1
                    gross_win += pnl
                    open_signal = None

            equity_curve.append(balance)

        if open_signal is not None:
            continue  # one position at a time

        sig = strategy_fn(window, resolved)
        if sig is None or sig.direction == Direction.HOLD.value:
            continue

        stop_dist = abs(sig.entry_price - sig.stop_loss)
        if stop_dist == 0:
            continue
        risk_amount = balance * req.risk_per_trade
        lots = max(specs.get("volume_min", 0.01), risk_amount / (stop_dist * contract))
        lots = round(lots / specs.get("volume_step", 0.01)) * specs.get("volume_step", 0.01)
        open_signal = sig
        open_lots = lots

    total = wins + losses
    winrate = wins / total if total else 0
    pf = gross_win / gross_loss if gross_loss else float("inf") if gross_win else 0
    expectancy = (winrate * (gross_win / wins if wins else 0)) - (
        (1 - winrate) * (gross_loss / losses if losses else 0)
    )
    result = BacktestResult(
        symbol=resolved,
        timeframe=req.timeframe.value,
        strategy=req.strategy,
        start_date=req.start_date,
        end_date=req.end_date,
        initial_balance=req.initial_balance,
        final_balance=balance,
        total_trades=total,
        wins=wins,
        losses=losses,
        winrate=winrate,
        profit_factor=pf if pf != float("inf") else 999.0,
        max_drawdown=_max_drawdown(equity_curve),
        expectancy=expectancy,
        pnl=balance - req.initial_balance,
    )
    logger.info("Backtest done: {}", result.model_dump())
    return result
