"""Open position endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.agents.execution_agent import get_execution_agent
from app.agents.portfolio_agent import get_portfolio_agent

router = APIRouter(prefix="/positions", tags=["positions"])


@router.get("")
def list_positions() -> list[dict]:
    return get_portfolio_agent().get_open_positions()


@router.post("/{ticket}/close")
def close_position(ticket: str) -> dict:
    pnl = get_execution_agent().close_position(ticket)
    if pnl is None:
        raise HTTPException(404, f"No open position with ticket {ticket}")
    return {"ticket": ticket, "pnl": pnl, "status": "closed"}
