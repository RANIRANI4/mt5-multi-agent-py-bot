"""MT5 connector.

Encapsulates all calls to the MetaTrader5 package. On non-Windows
hosts (or when USE_MT5_MOCK=true) it falls back to a deterministic
in-memory simulator so the rest of the system stays testable.

The simulator only produces synthetic candle data — it CANNOT place
real orders. Real orders go through MT5 directly, and only when
Settings.real_trading_unlocked is True.
"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

from app.config import get_settings
from app.logger import logger

# -------- Optional real MT5 import --------
_MT5: Any = None
_MT5_AVAILABLE = False

settings = get_settings()
if not settings.use_mt5_mock:
    try:
        import MetaTrader5 as _MT5  # type: ignore

        _MT5_AVAILABLE = True
    except Exception as exc:  # ImportError on non-Windows, etc.
        logger.warning(
            "MetaTrader5 package unavailable ({}). Falling back to mock.", exc
        )
        _MT5_AVAILABLE = False


# -------- Symbol mapping --------
# Common broker-suffix variants we'll probe when resolving a base symbol.
SYMBOL_VARIANTS: Dict[str, List[str]] = {
    "EURUSD": ["EURUSD", "EURUSDm", "EURUSD.a", "EURUSD.r", "EURUSD."],
    "GBPUSD": ["GBPUSD", "GBPUSDm", "GBPUSD.a", "GBPUSD.r"],
    "USDJPY": ["USDJPY", "USDJPYm", "USDJPY.a", "USDJPY.r"],
    "XAUUSD": ["XAUUSD", "GOLD", "XAUUSDm", "XAUUSD.a"],
    "US30": ["US30", "US30Cash", "DJ30", "WS30", "DJI"],
    "NAS100": ["NAS100", "USTEC", "US100", "NDX100", "NAS100Cash"],
    "SPX500": ["SPX500", "US500", "SP500", "SPX", "SPX500Cash"],
    "GER40": ["GER40", "DE40", "DAX40", "GER30", "DAX"],
    "BTCUSD": ["BTCUSD", "BTCUSDm", "BTCUSD.r", "BTCUSDT"],
    "ETHUSD": ["ETHUSD", "ETHUSDm", "ETHUSD.r", "ETHUSDT"],
}


# -------- Mock market data generator --------
class _MockMarket:
    """Synthetic price generator used when the real MT5 is unreachable.

    Produces a slow random-walk per symbol so indicators look realistic
    enough for development and tests, while clearly being fake.
    """

    _BASES: Dict[str, float] = {
        "EURUSD": 1.0850, "GBPUSD": 1.2700, "USDJPY": 155.20, "XAUUSD": 2380.0,
        "US30": 39000.0, "NAS100": 18500.0, "SPX500": 5200.0, "GER40": 18200.0,
        "BTCUSD": 65000.0, "ETHUSD": 3200.0,
    }
    _VOL: Dict[str, float] = {
        "EURUSD": 0.0005, "GBPUSD": 0.0007, "USDJPY": 0.10, "XAUUSD": 3.0,
        "US30": 60.0, "NAS100": 40.0, "SPX500": 8.0, "GER40": 35.0,
        "BTCUSD": 250.0, "ETHUSD": 18.0,
    }

    def __init__(self) -> None:
        self._rng = random.Random(42)
        self._last_close: Dict[str, float] = {}

    def candles(self, symbol: str, timeframe: str, count: int) -> pd.DataFrame:
        base = self._BASES.get(symbol.upper(), 100.0)
        vol = self._VOL.get(symbol.upper(), 1.0)
        step = _timeframe_to_minutes(timeframe)
        end = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        rows = []
        price = base
        rng = random.Random(hash((symbol, timeframe)) & 0xFFFFFFFF)
        for i in range(count):
            ts = end - timedelta(minutes=step * (count - i))
            drift = rng.gauss(0, vol)
            open_ = price
            close = max(0.01, price + drift)
            high = max(open_, close) + abs(rng.gauss(0, vol / 2))
            low = min(open_, close) - abs(rng.gauss(0, vol / 2))
            volume = rng.randint(100, 1000)
            rows.append(
                {
                    "time": ts,
                    "open": open_,
                    "high": high,
                    "low": low,
                    "close": close,
                    "tick_volume": volume,
                    "spread": 1,
                }
            )
            price = close
        # Remember the last close so subsequent tick() calls are coherent
        self._last_close[symbol.upper()] = price
        return pd.DataFrame(rows)

    def tick(self, symbol: str) -> Dict[str, float]:
        sym = symbol.upper()
        # Prefer the last close from candles() if we have it; that keeps
        # ticks coherent with what the strategy just analysed.
        base = self._last_close.get(sym, self._BASES.get(sym, 100.0))
        vol = self._VOL.get(sym, 1.0)
        # Small random walk around base, much smaller than the candle volatility
        bid = base + self._rng.gauss(0, vol * 0.1)
        # Spread in absolute price terms; realistic per-asset values
        spread_abs = {
            "EURUSD": 0.00010, "GBPUSD": 0.00012, "USDJPY": 0.012,
            "XAUUSD": 0.30, "US30": 3.0, "NAS100": 2.0, "SPX500": 0.8,
            "GER40": 2.5, "BTCUSD": 8.0, "ETHUSD": 1.5,
        }.get(sym, 0.001)
        ask = bid + spread_abs
        # Convert to "points" using the symbol's point size
        point = {
            "EURUSD": 1e-5, "GBPUSD": 1e-5, "USDJPY": 1e-3,
            "XAUUSD": 1e-2, "US30": 1.0, "NAS100": 1.0, "SPX500": 1e-1,
            "GER40": 1e-1, "BTCUSD": 1.0, "ETHUSD": 1e-1,
        }.get(sym, 1e-5)
        spread_points = max(1, int(round(spread_abs / point)))
        return {"bid": bid, "ask": ask, "spread_points": spread_points}


def _timeframe_to_minutes(tf: str) -> int:
    return {
        "M1": 1, "M5": 5, "M15": 15, "M30": 30,
        "H1": 60, "H4": 240, "D1": 1440,
    }.get(tf.upper(), 15)


def _timeframe_to_mt5(tf: str) -> int:
    if not _MT5_AVAILABLE:
        return 0
    return {
        "M1": _MT5.TIMEFRAME_M1, "M5": _MT5.TIMEFRAME_M5,
        "M15": _MT5.TIMEFRAME_M15, "M30": _MT5.TIMEFRAME_M30,
        "H1": _MT5.TIMEFRAME_H1, "H4": _MT5.TIMEFRAME_H4,
        "D1": _MT5.TIMEFRAME_D1,
    }.get(tf.upper(), _MT5.TIMEFRAME_M15)


# -------- Connector --------
class MT5Connector:
    """Unified API. Real MT5 if available, mock otherwise."""

    def __init__(self) -> None:
        self._mock = _MockMarket()
        self._connected = False
        self._mode_is_real = False
        self._resolved_cache: Dict[str, Optional[str]] = {}

    # ---- lifecycle ----
    def connect(self) -> bool:
        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            logger.info("MT5 mock mode active (no real connection).")
            self._connected = True
            self._mode_is_real = False
            return True

        kwargs = {}
        if settings.mt5_path:
            kwargs["path"] = settings.mt5_path
        if not _MT5.initialize(**kwargs):
            logger.error("MT5 initialize() failed: {}", _MT5.last_error())
            return False

        if settings.mt5_login and settings.mt5_password and settings.mt5_server:
            ok = _MT5.login(
                login=int(settings.mt5_login),
                password=settings.mt5_password,
                server=settings.mt5_server,
            )
            if not ok:
                logger.error("MT5 login failed: {}", _MT5.last_error())
                _MT5.shutdown()
                return False

        acc = _MT5.account_info()
        if acc is None:
            logger.error("MT5 connected but account_info() returned None.")
            return False

        self._mode_is_real = acc.trade_mode == _MT5.ACCOUNT_TRADE_MODE_REAL
        if self._mode_is_real and not settings.real_trading_unlocked:
            logger.warning(
                "Connected to a REAL account but safety locks are NOT all set. "
                "Real orders will be blocked by the Execution Agent."
            )

        self._connected = True
        logger.info(
            "MT5 connected. login={} server={} real={}",
            acc.login, acc.server, self._mode_is_real,
        )
        return True

    def disconnect(self) -> None:
        if _MT5_AVAILABLE and not settings.use_mt5_mock:
            _MT5.shutdown()
        self._connected = False

    # ---- symbol resolution ----
    def get_symbols(self) -> List[str]:
        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            # Mock: pretend the broker offers the canonical names.
            return list(SYMBOL_VARIANTS.keys())
        syms = _MT5.symbols_get() or []
        return [s.name for s in syms]

    def resolve_symbol(self, base_symbol: str) -> Optional[str]:
        """Find the broker-specific name for a canonical symbol.

        Example: 'EURUSD' might be 'EURUSDm' or 'EURUSD.a' depending on broker.
        """
        base = base_symbol.upper()
        if base in self._resolved_cache:
            return self._resolved_cache[base]

        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            self._resolved_cache[base] = base
            return base

        available = {s.name.upper(): s.name for s in (_MT5.symbols_get() or [])}
        # 1. Exact match
        if base in available:
            self._resolved_cache[base] = available[base]
            return available[base]
        # 2. Known variants
        for cand in SYMBOL_VARIANTS.get(base, []):
            if cand.upper() in available:
                resolved = available[cand.upper()]
                self._resolved_cache[base] = resolved
                return resolved
        # 3. Fuzzy: any symbol starting with base
        for upper, original in available.items():
            if upper.startswith(base):
                self._resolved_cache[base] = original
                return original

        self._resolved_cache[base] = None
        logger.warning("Could not resolve symbol '{}'", base)
        return None

    # ---- market data ----
    def get_candles(self, symbol: str, timeframe: str, count: int = 300) -> pd.DataFrame:
        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            return self._mock.candles(symbol, timeframe, count)

        rates = _MT5.copy_rates_from_pos(symbol, _timeframe_to_mt5(timeframe), 0, count)
        if rates is None or len(rates) == 0:
            logger.warning("No candles for {} {}", symbol, timeframe)
            return pd.DataFrame()
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        return df

    def get_current_tick(self, symbol: str) -> Dict[str, float]:
        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            return self._mock.tick(symbol)
        tick = _MT5.symbol_info_tick(symbol)
        if tick is None:
            return {"bid": 0.0, "ask": 0.0, "spread_points": 0}
        info = _MT5.symbol_info(symbol)
        point = info.point if info else 1e-5
        spread_pts = int(round((tick.ask - tick.bid) / point)) if point else 0
        return {"bid": tick.bid, "ask": tick.ask, "spread_points": spread_pts}

    def get_spread(self, symbol: str) -> int:
        return int(self.get_current_tick(symbol)["spread_points"])

    def is_market_open(self, symbol: str) -> bool:
        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            # Mock: crypto = always open, FX = Mon–Fri.
            now = datetime.now(timezone.utc)
            if symbol.upper().startswith(("BTC", "ETH")):
                return True
            return now.weekday() < 5
        info = _MT5.symbol_info(symbol)
        if info is None:
            return False
        return bool(info.trade_mode)

    def symbol_specs(self, symbol: str) -> Dict[str, float]:
        """Returns volume_min/max/step, point, contract_size, etc.

        Falls back to safe defaults under mock mode.
        """
        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            sym = symbol.upper()
            crypto = sym.startswith(("BTC", "ETH"))
            indices = sym in {"US30", "NAS100", "SPX500", "GER40"}
            jpy = sym.endswith("JPY")
            return {
                "volume_min": 0.01 if not indices else 0.1,
                "volume_max": 100.0,
                "volume_step": 0.01 if not indices else 0.1,
                "point": 0.01 if jpy or indices or crypto else 0.00001,
                "digits": 2 if (jpy or indices or crypto) else 5,
                "contract_size": 100000.0 if not (indices or crypto) else 1.0,
                "tick_value": 1.0,
            }
        info = _MT5.symbol_info(symbol)
        if info is None:
            return {}
        return {
            "volume_min": info.volume_min,
            "volume_max": info.volume_max,
            "volume_step": info.volume_step,
            "point": info.point,
            "digits": info.digits,
            "contract_size": info.trade_contract_size,
            "tick_value": info.trade_tick_value,
        }

    # ---- account ----
    def account_info(self) -> Dict[str, Any]:
        if not _MT5_AVAILABLE or settings.use_mt5_mock:
            return {
                "balance": 10000.0,
                "equity": 10000.0,
                "margin": 0.0,
                "free_margin": 10000.0,
                "currency": "USD",
                "leverage": 100,
                "is_demo": True,
            }
        acc = _MT5.account_info()
        if acc is None:
            return {}
        return {
            "balance": acc.balance,
            "equity": acc.equity,
            "margin": acc.margin,
            "free_margin": acc.margin_free,
            "currency": acc.currency,
            "leverage": acc.leverage,
            "is_demo": acc.trade_mode != _MT5.ACCOUNT_TRADE_MODE_REAL,
        }

    @property
    def is_real_account(self) -> bool:
        return self._mode_is_real

    @property
    def is_mock(self) -> bool:
        return not _MT5_AVAILABLE or settings.use_mt5_mock


# Singleton
_connector: Optional[MT5Connector] = None


def get_connector() -> MT5Connector:
    global _connector
    if _connector is None:
        _connector = MT5Connector()
    return _connector
