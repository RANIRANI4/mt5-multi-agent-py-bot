"""Health endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings
from app.services.mt5_connector import get_connector

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    conn = get_connector()
    return {
        "status": "ok",
        "mock_mode": conn.is_mock,
        "real_trading_unlocked": settings.real_trading_unlocked,
        "mt5_account_mode": settings.mt5_account_mode,
        "symbols": settings.symbols_list,
    }
