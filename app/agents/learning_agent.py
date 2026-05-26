"""Learning Agent.

Reports performance metrics. Does NOT mutate strategies in production
without explicit human validation — that's deliberate.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Dict, Optional

from sqlalchemy import select

from app.db import session_scope
from app.models import DailyReport, Trade


def _metrics_from_trades(trades) -> Dict[str, float]:
    wins = [t.pnl for t in trades if t.pnl is not None and t.pnl > 0]
    losses = [t.pnl for t in trades if t.pnl is not None and t.pnl <= 0]
    total = len(wins) + len(losses)
    winrate = len(wins) / total if total else 0.0
    avg_win = sum(wins) / len(wins) if wins else 0.0
    avg_loss = sum(losses) / len(losses) if losses else 0.0
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    pf = gross_win / gross_loss if gross_loss else (999.0 if gross_win else 0.0)
    expectancy = (winrate * avg_win) + ((1 - winrate) * avg_loss)
    pnl = gross_win - gross_loss
    return {
        "total": total,
        "wins": len(wins),
        "losses": len(losses),
        "winrate": winrate,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "profit_factor": pf,
        "expectancy": expectancy,
        "pnl": pnl,
    }


class LearningAgent:
    def daily_report(self, day: Optional[date] = None) -> dict:
        day = day or datetime.utcnow().date()
        start = datetime.combine(day, datetime.min.time())
        end = start + timedelta(days=1)
        with session_scope() as db:
            trades = db.execute(
                select(Trade)
                .where(Trade.closed_at >= start)
                .where(Trade.closed_at < end)
            ).scalars().all()
            metrics = _metrics_from_trades(trades)

            # Upsert DailyReport
            row = db.execute(
                select(DailyReport).where(DailyReport.date == day)
            ).scalar_one_or_none()
            if row is None:
                row = DailyReport(date=day)
                db.add(row)
            row.total_trades = metrics["total"]
            row.wins = metrics["wins"]
            row.losses = metrics["losses"]
            row.winrate = metrics["winrate"]
            row.pnl = metrics["pnl"]
            row.profit_factor = metrics["profit_factor"]
        return {**metrics, "date": day.isoformat()}

    def performance_by_strategy(self) -> Dict[str, dict]:
        with session_scope() as db:
            trades = db.execute(
                select(Trade).where(Trade.status == "CLOSED")
            ).scalars().all()
        by_strat: Dict[str, list] = {}
        for t in trades:
            by_strat.setdefault(t.strategy_name, []).append(t)
        return {name: _metrics_from_trades(ts) for name, ts in by_strat.items()}

    def log_cycle(self) -> None:
        # Hook for periodic introspection; intentionally light.
        pass


_agent: Optional[LearningAgent] = None


def get_learning_agent() -> LearningAgent:
    global _agent
    if _agent is None:
        _agent = LearningAgent()
    return _agent
