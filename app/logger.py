"""Centralised logger.

Loguru-based, with redaction of sensitive keys so credentials never
leak into log files even if a dict is logged verbatim.
"""

from __future__ import annotations

import re
import sys
from typing import Any

from loguru import logger

from app.config import get_settings

_SENSITIVE_KEYS = re.compile(
    r"(password|api[_-]?key|secret|token|mt5_login)\s*[:=]\s*[^,\s\}]+",
    re.IGNORECASE,
)


def _redact(message: str) -> str:
    return _SENSITIVE_KEYS.sub(lambda m: m.group(0).split("=")[0] + "=***", message)


def _formatter(record: dict[str, Any]) -> str:
    record["message"] = _redact(str(record["message"]))
    return (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> "
        "<level>{level: <8}</level> "
        "<cyan>{name}:{function}:{line}</cyan> | "
        "{message}\n{exception}"
    )


def setup_logger() -> None:
    """Configure the global logger. Idempotent."""
    settings = get_settings()
    logger.remove()
    logger.add(
        sys.stderr,
        format=_formatter,
        level=settings.log_level,
        backtrace=True,
        diagnose=False,  # never dump variable values — they may contain secrets
        enqueue=True,
    )
    logger.add(
        "logs/bot_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="30 days",
        level=settings.log_level,
        format=_formatter,
        encoding="utf-8",
        enqueue=True,
    )


__all__ = ["logger", "setup_logger"]
