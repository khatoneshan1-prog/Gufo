"""گرفتن کندل از توبیت (اسپات/فیوچرز) و Twelve Data (فارکس).

خروجی همه توابع یکسان است: لیست کندل‌ها، از قدیمی به جدید:
    [{"t": ms, "o": float, "h": float, "l": float, "c": float, "v": float}, ...]
"""
import asyncio
import time
from datetime import datetime, timezone

import aiohttp

import config

TOOBIT = "https://api.toobit.com"
TWELVE = "https://api.twelvedata.com"
BINANCE_SPOT = config.BINANCE_SPOT_URL
BINANCE_FUT = config.BINANCE_FUT_URL

_session: aiohttp.ClientSession | None = None
_cache: dict[tuple, tuple[float, list]] = {}
CACHE_SEC = 60  # جلوگیری از درخواست تکراری در یک دقیقه


class MarketError(Exception):
    pass


async def _get(url: str, params: dict):
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
    async with _session.get(url, params=params) as r:
        if r.status != 200:
            raise MarketError(f"HTTP {r.status}")
        return await r.json(content_type=None)


async def close():
    if _session and not _session.closed:
        await _session.close()


def _cached(key):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SEC:
        return hit[1]
    return None


# ---------------- Toobit ----------------
def toobit_symbol(coin: str, market: str) -> str:
    coin = coin.upper()
    if market == "futures":
        return config.TOOBIT_FUTURES_FMT.format(coin=coin)
    return f"{coin}USDT"


async def toobit_klines(coin: str, market: str, interval: str, limit: int = 300) -> list[dict]:
    """market: 'spot' یا 'futures'"""
    symbol = toobit_symbol(coin, market)
    key = ("tb", symbol, interval, limit)
    if (c := _cached(key)) is not None:
        return c
    data = await _get(f"{TOOBIT}/quote/v1/klines",
                      {"symbol": symbol, "interval": interval, "limit": limit})
    if not isinstance(data, list) or not data:
        raise MarketError(f"داده‌ای برای {symbol} نیامد: {data}")
    candles = [
        {"t": int(k[0]), "o": float(k[1]), "h": float(k[2]),
         "l": float(k[3]), "c": float(k[4]), "v": float(k[5])}
        for k in data
    ]
    candles.sort(key=lambda x: x["t"])
    _cache[key] = (time.time(), candles)
    return candles


async def toobit_history(coin: str, mtype: str, interval: str, total: int) -> list[dict]:
    """تاریخچه‌ی طولانی با صفحه‌بندی از جدید به قدیم (هر صفحه حداکثر ۱۰۰۰ کندل). برای بک‌تست."""
    symbol = toobit_symbol(coin, mtype)
    out: list[dict] = []
    end = None
    while len(out) < total:
        params = {"symbol": symbol, "interval": interval, "limit": 1000}
        if end:
            params["endTime"] = end
        data = await _get(f"{TOOBIT}/quote/v1/klines", params)
        if not isinstance(data, list) or not data:
            break
        chunk = sorted(
            ({"t": int(k[0]), "o": float(k[1]), "h": float(k[2]),
              "l": float(k[3]), "c": float(k[4]), "v": float(k[5])} for k in data),
            key=lambda x: x["t"])
        if out and chunk[0]["t"] >= out[0]["t"]:
            break                       # API به endTime توجه نکرد؛ از حلقه‌ی بی‌نهایت جلوگیری
        out = chunk + out
        end = chunk[0]["t"] - 1
        await asyncio.sleep(0.3)
    seen, uniq = set(), []
    for c in out:
        if c["t"] not in seen:
            seen.add(c["t"]); uniq.append(c)
    return uniq[-total:]


async def toobit_price(coin: str, market: str) -> float:
    symbol = toobit_symbol(coin, market)
    path = "/quote/v1/contract/ticker/price" if market == "futures" else "/quote/v1/ticker/price"
    data = await _get(f"{TOOBIT}{path}", {"symbol": symbol})
    if isinstance(data, list):
        data = data[0] if data else {}
    try:
        return float(data["p"] if "p" in data else data["price"])
    except (KeyError, TypeError, ValueError):
        # در صورت تغییر فرمت، از آخرین کندل ۱ دقیقه استفاده کن
        k = await toobit_klines(coin, market, "1m", 2)
        return k[-1]["c"]


# ---------------- Binance (عمومی، بدون کلید) ----------------
def _bn_base(market: str) -> tuple[str, str]:
    """(آدرس پایه، مسیر) برای کندل و قیمت؛ اسپات از data-api، فیوچرز از fapi."""
    return (BINANCE_FUT, "/fapi/v1") if market == "futures" else (BINANCE_SPOT, "/api/v3")


async def binance_klines(coin: str, market: str, interval: str, limit: int = 300) -> list[dict]:
    symbol = f"{coin.upper()}USDT"
    key = ("bn", market, symbol, interval, limit)
    if (c := _cached(key)) is not None:
        return c
    base, path = _bn_base(market)
    try:
        data = await _get(f"{base}{path}/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    except MarketError as e:
        if market == "futures" and "451" in str(e):      # فیوچرز بایننس از این سرور بلاک است
            return await binance_klines(coin, "spot", interval, limit)   # جایگزین: دیتای اسپات
        raise
    if not isinstance(data, list) or not data:
        raise MarketError(f"Binance: no data for {symbol}: {data}")
    candles = [{"t": int(k[0]), "o": float(k[1]), "h": float(k[2]), "l": float(k[3]),
                "c": float(k[4]), "v": float(k[5])} for k in data]
    candles.sort(key=lambda x: x["t"])
    _cache[key] = (time.time(), candles)
    return candles


async def binance_price(coin: str, market: str) -> float:
    base, path = _bn_base(market)
    try:
        data = await _get(f"{base}{path}/ticker/price", {"symbol": f"{coin.upper()}USDT"})
    except MarketError as e:
        if market == "futures" and "451" in str(e):
            return await binance_price(coin, "spot")
        raise
    return float(data["price"])


# ---------------- Forex (Twelve Data) ----------------
_TD_INTERVAL = {"15m": "15min", "1h": "1h", "4h": "4h", "1d": "1day"}


async def forex_klines(pair: str, interval: str, limit: int = 300) -> list[dict]:
    if not config.TWELVEDATA_KEY:
        raise MarketError("کلید TWELVEDATA_KEY تنظیم نشده")
    key = ("td", pair, interval, limit)
    if (c := _cached(key)) is not None:
        return c
    data = await _get(f"{TWELVE}/time_series", {
        "symbol": pair, "interval": _TD_INTERVAL[interval],
        "outputsize": limit, "apikey": config.TWELVEDATA_KEY, "timezone": "UTC",
    })
    if data.get("status") != "ok":
        raise MarketError(data.get("message", "خطای Twelve Data"))
    candles = []
    for v in data["values"]:
        dt = datetime.fromisoformat(v["datetime"]).replace(tzinfo=timezone.utc)
        candles.append({"t": int(dt.timestamp() * 1000), "o": float(v["open"]), "h": float(v["high"]),
                        "l": float(v["low"]), "c": float(v["close"]),
                        "v": float(v.get("volume") or 0)})
    candles.sort(key=lambda x: x["t"])
    _cache[key] = (time.time(), candles)
    return candles


async def forex_price(pair: str) -> float:
    data = await _get(f"{TWELVE}/price", {"symbol": pair, "apikey": config.TWELVEDATA_KEY})
    return float(data["price"])


# ---------------- واحد ----------------
async def klines(market: str, symbol: str, interval: str, limit: int = 300, ex: str = "toobit"):
    """ex: صرافی منبع داده (toobit / binance)؛ فارکس همیشه از Twelve Data می‌آید."""
    if market == "forex":
        return await forex_klines(symbol, interval, limit)
    if ex == "binance":
        return await binance_klines(symbol, market, interval, limit)
    return await toobit_klines(symbol, market, interval, limit)


async def price(market: str, symbol: str, ex: str = "toobit") -> float:
    if market == "forex":
        return await forex_price(symbol)
    if ex == "binance":
        return await binance_price(symbol, market)
    return await toobit_price(symbol, market)
