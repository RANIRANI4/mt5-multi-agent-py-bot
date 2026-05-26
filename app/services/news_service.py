"""News filter — real provider.

Source: Forex Factory weekly calendar (public XML feed).

Pipeline:
  1. Fetch FF weekly XML (cached in Redis for 1 hour)
  2. Parse high-impact events
  3. For each symbol, derive the relevant currencies and check whether
     any high-impact event falls within +/- BLOCK_WINDOW_MINUTES

Failure mode: if the feed is unreachable, log a warning and FAIL OPEN
(no block). A transient news provider outage should not stop trading.
The Risk Agent still applies its own limits.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Set

import httpx
import redis

from app.config import get_settings
from app.logger import logger


FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
CACHE_KEY = "news:ff:thisweek"
CACHE_TTL_SECONDS = 3600
BLOCK_WINDOW_MINUTES = 30


# Map symbols to currencies/regions whose news should block them.
SYMBOL_TO_CURRENCIES = {
    "EURUSD": {"EUR", "USD"},
    "GBPUSD": {"GBP", "USD"},
    "USDJPY": {"USD", "JPY"},
    "XAUUSD": {"USD"},
    "US30":   {"USD"},
    "NAS100": {"USD"},
    "SPX500": {"USD"},
    "GER40":  {"EUR"},
    "BTCUSD": set(),
    "ETHUSD": set(),
}


@dataclass
class NewsEvent:
    title: str
    country: str
    impact: str
    time: datetime


class NewsService:
    HIGH_IMPACT_KEYWORDS = ("CPI", "NFP", "FOMC", "ECB", "BOE", "RATE DECISION", "GDP")

    def __init__(self) -> None:
        self.settings = get_settings()
        self._redis: Optional[redis.Redis] = None
        try:
            self._redis = redis.from_url(self.settings.redis_url, decode_responses=True)
            self._redis.ping()
        except Exception as exc:
            logger.warning("Redis unavailable for news cache: {}", exc)
            self._redis = None

    def upcoming_high_impact(self, hours: int = 1) -> List[NewsEvent]:
        if not self.settings.use_news_filter:
            return []
        events = self._get_events()
        now = datetime.now(timezone.utc)
        horizon = now + timedelta(hours=hours)
        return [e for e in events if e.impact == "High" and now <= e.time <= horizon]

    def is_blocked(self, symbol: str) -> bool:
        if not self.settings.use_news_filter:
            return False
        currencies = SYMBOL_TO_CURRENCIES.get(symbol.upper(), set())
        if not currencies:
            return False
        events = self._get_events()
        now = datetime.now(timezone.utc)
        window = timedelta(minutes=BLOCK_WINDOW_MINUTES)
        for e in events:
            if e.impact != "High":
                continue
            if e.country not in currencies:
                continue
            if abs((e.time - now).total_seconds()) <= window.total_seconds():
                logger.info(
                    "News block on {}: {} {} @ {} UTC",
                    symbol, e.country, e.title, e.time.isoformat(),
                )
                return True
        return False

    def _get_events(self) -> List[NewsEvent]:
        cached = self._read_cache()
        if cached is not None:
            return cached
        try:
            with httpx.Client(timeout=10.0) as c:
                resp = c.get(FF_URL, headers={"User-Agent": "mt5-bot/1.0"})
                resp.raise_for_status()
                xml_text = resp.text
        except Exception as exc:
            logger.warning("Failed to fetch FF calendar: {} - failing open.", exc)
            return []
        events = self._parse(xml_text)
        self._write_cache(events, xml_text)
        return events

    @staticmethod
    def _parse(xml_text: str) -> List[NewsEvent]:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            logger.error("FF XML parse error: {}", exc)
            return []
        events: List[NewsEvent] = []
        for evt in root.findall(".//event"):
            try:
                title = (evt.findtext("title") or "").strip()
                country = (evt.findtext("country") or "").strip().upper()
                impact = (evt.findtext("impact") or "").strip().capitalize()
                date_str = (evt.findtext("date") or "").strip()
                time_str = (evt.findtext("time") or "").strip()
                if not date_str or not time_str:
                    continue
                dt = NewsService._parse_ff_datetime(date_str, time_str)
                if dt is None:
                    continue
                events.append(NewsEvent(title=title, country=country, impact=impact, time=dt))
            except Exception:
                continue
        return events

    @staticmethod
    def _parse_ff_datetime(date_str: str, time_str: str) -> Optional[datetime]:
        """FF time is US Eastern. Convert to UTC using zoneinfo if available."""
        try:
            naive = datetime.strptime(f"{date_str} {time_str}", "%m-%d-%Y %I:%M%p")
        except ValueError:
            return None
        try:
            from zoneinfo import ZoneInfo
            return naive.replace(tzinfo=ZoneInfo("America/New_York")).astimezone(timezone.utc)
        except Exception:
            return naive.replace(tzinfo=timezone(timedelta(hours=-5))).astimezone(timezone.utc)

    def _read_cache(self) -> Optional[List[NewsEvent]]:
        if self._redis is None:
            return None
        try:
            raw = self._redis.get(CACHE_KEY)
            if not raw:
                return None
            return self._parse(raw)
        except Exception:
            return None

    def _write_cache(self, events: List[NewsEvent], xml_text: str) -> None:
        if self._redis is None or not events:
            return
        try:
            self._redis.setex(CACHE_KEY, CACHE_TTL_SECONDS, xml_text)
        except Exception:
            pass


_news: Optional[NewsService] = None


def get_news_service() -> NewsService:
    global _news
    if _news is None:
        _news = NewsService()
    return _news
