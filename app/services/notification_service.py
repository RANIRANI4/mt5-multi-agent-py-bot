"""Notification service stub.

Wire to Telegram / Discord / email later. For now, logs are the alert.
"""

from __future__ import annotations

from app.logger import logger


class NotificationService:
    def alert(self, level: str, message: str) -> None:
        logger.bind(channel="alert").log(level.upper(), message)


_notif: NotificationService | None = None


def get_notification_service() -> NotificationService:
    global _notif
    if _notif is None:
        _notif = NotificationService()
    return _notif
