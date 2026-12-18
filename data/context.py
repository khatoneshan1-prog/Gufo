"""زمینه‌ی تحلیل: روند تایم‌فریم بالاتر و جهت کلی بازار (BTC) برای فیلتر سیگنال‌ها."""
from data import market
from strategy.signals import htf_trend

HTF = {"15m": "1h", "1h": "4h", "4h": "1d", "1d": None}


async def get_context(mk: str, sym: str, tf: str, ex: str = "toobit") -> dict:
    """در صورت خطا در گرفتن داده، استثنا می‌دهد (بهتر است سیگنال ندهیم تا بدون فیلتر بدهیم)."""
    ctx = {"htf": None, "regime": None}
    htf_tf = HTF.get(tf)
    if htf_tf:
        ctx["htf"] = htf_trend((await market.klines(mk, sym, htf_tf, 300, ex=ex))[:-1])
    if mk != "forex" and sym != "BTC":
        btc = await market.klines(mk, "BTC", htf_tf or "1d", 300, ex=ex)
        ctx["regime"] = htf_trend(btc[:-1])
    return ctx
