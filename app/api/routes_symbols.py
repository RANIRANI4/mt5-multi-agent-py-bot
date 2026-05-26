"""Symbol discovery endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.agents.market_data_agent import get_market_data_agent
from app.config import get_settings

router = APIRouter(prefix="/symbols", tags=["symbols"])


@router.get("")
def list_symbols() -> dict:
    md = get_market_data_agent()
    md.connect()
    available = md.get_symbols()
    resolved = {s: md.resolve_symbol(s) for s in get_settings().symbols_list}
    return {"available_count": len(available), "configured": resolved}


@router.get("/{base}")
def resolve_symbol(base: str) -> dict:
    md = get_market_data_agent()
    md.connect()
    resolved = md.resolve_symbol(base)
    if resolved is None:
        raise HTTPException(404, f"Cannot resolve symbol {base}")
    return {
        "base": base.upper(),
        "resolved": resolved,
        "spread": md.get_spread(resolved),
        "open": md.is_market_open(resolved),
    }
