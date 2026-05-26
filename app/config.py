"""Application configuration.

All settings come from environment variables (or a local `.env`).
Real-trading activation requires three independent flags to be true;
this is intentional and must not be loosened.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed app configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- DB / cache ---
    database_url: str = "postgresql://user:password@postgres:5432/mt5bot"
    redis_url: str = "redis://redis:6379/0"

    # --- MT5 credentials ---
    mt5_login: str = ""
    mt5_password: str = ""
    mt5_server: str = ""
    mt5_path: str = ""

    # --- SAFETY LOCKS ---
    real_trading_enabled: bool = False
    confirm_real_trading: bool = False
    mt5_account_mode: Literal["demo", "real"] = "demo"

    # --- Risk ---
    default_risk_per_trade: float = 0.005
    max_risk_per_trade: float = 0.01
    max_daily_loss: float = 0.03
    max_weekly_loss: float = 0.08
    max_open_positions: int = 5
    max_positions_per_symbol: int = 1
    max_correlated_positions: int = 2

    # --- Trade quality ---
    min_rr_ratio: float = 1.5
    default_rr_ratio: float = 2.0
    max_spread_points: int = 30
    max_slippage_points: int = 20

    # --- Optional features ---
    use_news_filter: bool = True
    use_sentiment_agent: bool = False
    use_llm_analysis: bool = False

    # --- Loop ---
    bot_interval_seconds: int = 30
    timezone: str = "Europe/Paris"

    # --- Symbols ---
    symbols: str = "EURUSD,GBPUSD,USDJPY,XAUUSD,US30,NAS100,SPX500,GER40,BTCUSD,ETHUSD"

    # --- Dev ---
    use_mt5_mock: bool = True
    log_level: str = "INFO"

    @field_validator("default_risk_per_trade", "max_risk_per_trade")
    @classmethod
    def _risk_bounds(cls, v: float) -> float:
        if not 0 < v <= 0.05:
            raise ValueError(
                "Risk per trade must be in (0, 0.05]. "
                "Anything above 5% per trade is unsafe."
            )
        return v

    @field_validator("max_daily_loss", "max_weekly_loss")
    @classmethod
    def _dd_bounds(cls, v: float) -> float:
        if not 0 < v <= 0.5:
            raise ValueError("Drawdown limits must be in (0, 0.5].")
        return v

    @property
    def symbols_list(self) -> List[str]:
        return [s.strip().upper() for s in self.symbols.split(",") if s.strip()]

    @property
    def real_trading_unlocked(self) -> bool:
        """Returns True ONLY when all three locks are explicitly flipped.

        This is the single source of truth used by the execution agent.
        """
        return (
            self.real_trading_enabled
            and self.confirm_real_trading
            and self.mt5_account_mode == "real"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
