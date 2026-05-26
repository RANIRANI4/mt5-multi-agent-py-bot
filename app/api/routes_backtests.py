"""Backtest endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import BacktestRequest, BacktestResult
from app.services.backtest_service import run_backtest
from app.strategies import breakout, mean_reversion, trend_following

router = APIRouter(prefix="/backtest", tags=["backtest"])


_STRATEGIES = {
    "trend_following": trend_following.generate,
    "breakout": breakout.generate,
    "mean_reversion": mean_reversion.generate,
}


@router.post("", response_model=BacktestResult)
def backtest(req: BacktestRequest) -> BacktestResult:
    fn = _STRATEGIES.get(req.strategy)
    if fn is None:
        raise HTTPException(400, f"Unknown strategy '{req.strategy}'")
    try:
        return run_backtest(req, fn)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
