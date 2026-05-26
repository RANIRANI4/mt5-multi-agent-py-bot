"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    routes_backtests,
    routes_dashboard,
    routes_health,
    routes_positions,
    routes_signals,
    routes_symbols,
    routes_trades,
)
from app.config import get_settings
from app.db import init_db
from app.logger import logger, setup_logger


STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    setup_logger()
    settings = get_settings()
    logger.info(
        "Starting API. real_trading_unlocked={} mock={}",
        settings.real_trading_unlocked,
        settings.use_mt5_mock,
    )
    if settings.real_trading_unlocked:
        logger.warning(
            "REAL TRADING IS UNLOCKED. The bot may place live orders. "
            "Double-check this is intentional."
        )
    try:
        init_db()
    except Exception as exc:
        logger.exception("DB init failed: {}", exc)
    yield
    logger.info("API shutdown.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="MT5 Multi-Agent Trading Bot",
        version="0.1.0",
        description=(
            "Multi-agent algorithmic trading bot for MetaTrader 5. "
            "Defaults to paper trading. Real orders require three explicit "
            "safety locks AND a real MT5 account."
        ),
        lifespan=lifespan,
    )
    # Permissive CORS — the dashboard is served from the same origin,
    # but having this open simplifies local development from a separate
    # frontend during prototyping.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(routes_health.router)
    app.include_router(routes_symbols.router)
    app.include_router(routes_signals.router)
    app.include_router(routes_trades.router)
    app.include_router(routes_positions.router)
    app.include_router(routes_backtests.router)
    app.include_router(routes_dashboard.router)

    # ---- Static dashboard ----
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

        @app.get("/dashboard", include_in_schema=False)
        def dashboard_page():
            return FileResponse(STATIC_DIR / "index.html")

        @app.get("/", include_in_schema=False)
        def root_redirect():
            return RedirectResponse(url="/dashboard")

    return app


app = create_app()
