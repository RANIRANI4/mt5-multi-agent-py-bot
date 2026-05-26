"""Dashboard endpoints + bot lifecycle control."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.agents.learning_agent import get_learning_agent
from app.agents.portfolio_agent import get_portfolio_agent
from app.agents.supervisor_agent import get_supervisor
from app.config import get_settings
from app.db import session_scope
from app.models import RiskEvent

router = APIRouter(tags=["dashboard"])


@router.get("/account")
def account() -> dict:
    return get_portfolio_agent().get_account_state().model_dump()


@router.get("/risk")
def risk_events(limit: int = 50) -> list[dict]:
    with session_scope() as db:
        rows = db.execute(
            select(RiskEvent).order_by(RiskEvent.created_at.desc()).limit(limit)
        ).scalars().all()
        return [
            {
                "id": r.id,
                "symbol": r.symbol,
                "reason": r.reason,
                "severity": r.severity,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]


@router.get("/performance/daily")
def performance_daily() -> dict:
    return get_learning_agent().daily_report()


@router.get("/performance/by_strategy")
def performance_by_strategy() -> dict:
    return get_learning_agent().performance_by_strategy()


# ---- Bot control ----
@router.post("/bot/start")
def bot_start() -> dict:
    ok = get_supervisor().start()
    return {"started": ok}


@router.post("/bot/stop")
def bot_stop() -> dict:
    get_supervisor().stop()
    return {"stopped": True}


@router.post("/bot/pause")
def bot_pause() -> dict:
    get_supervisor().pause()
    return {"paused": True}


@router.post("/bot/resume")
def bot_resume() -> dict:
    get_supervisor().resume()
    return {"paused": False}


@router.get("/bot/status")
def bot_status() -> dict:
    s = get_settings()
    return {
        "running": get_supervisor().is_running(),
        "real_trading_unlocked": s.real_trading_unlocked,
        "mode": "REAL" if s.real_trading_unlocked else "PAPER",
    }
