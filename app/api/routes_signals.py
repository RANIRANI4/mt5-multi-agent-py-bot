"""Signal endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.db import session_scope
from app.models import Signal as SignalModel

router = APIRouter(prefix="/signals", tags=["signals"])


@router.get("")
def list_signals(limit: int = 50) -> list[dict]:
    with session_scope() as db:
        rows = db.execute(
            select(SignalModel).order_by(SignalModel.created_at.desc()).limit(limit)
        ).scalars().all()
        return [
            {
                "id": s.id,
                "symbol": s.symbol,
                "timeframe": s.timeframe,
                "direction": s.direction,
                "confidence": s.confidence,
                "entry_price": s.entry_price,
                "stop_loss": s.stop_loss,
                "take_profit": s.take_profit,
                "rr_ratio": s.rr_ratio,
                "strategy_name": s.strategy_name,
                "status": s.status,
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ]
