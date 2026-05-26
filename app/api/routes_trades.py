"""Trade history endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.db import session_scope
from app.models import Trade

router = APIRouter(prefix="/trades", tags=["trades"])


@router.get("")
def list_trades(status: str | None = None, limit: int = 100) -> list[dict]:
    with session_scope() as db:
        q = select(Trade).order_by(Trade.opened_at.desc()).limit(limit)
        if status:
            q = q.where(Trade.status == status.upper())
        rows = db.execute(q).scalars().all()
        return [
            {
                "id": t.id,
                "mode": t.mode,
                "symbol": t.symbol,
                "direction": t.direction,
                "lot_size": t.lot_size,
                "entry_price": t.entry_price,
                "stop_loss": t.stop_loss,
                "take_profit": t.take_profit,
                "exit_price": t.exit_price,
                "pnl": t.pnl,
                "status": t.status,
                "strategy_name": t.strategy_name,
                "ticket": t.ticket,
                "opened_at": t.opened_at.isoformat(),
                "closed_at": t.closed_at.isoformat() if t.closed_at else None,
            }
            for t in rows
        ]
