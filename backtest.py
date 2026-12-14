"""بک‌تست روی تاریخچه‌ی واقعی توبیت (فقط ادمین، دستور /backtest).

همان تابع analyze ربات را کندل‌به‌کندل روی گذشته اجرا می‌کند و نتیجه‌ی سیگنال‌ها را مثل پیگیر
واقعی شبیه‌سازی می‌کند (تارگت ۱/۲/۳، استاپ روی ورود بعد از تارگت ۱). اگر در یک کندل هم استاپ و هم
تارگت لمس شود، محتاطانه «استاپ اول» فرض می‌شود. کارمزد رفت‌وبرگشت هم کم می‌شود (BT_FEE).

نسخه‌ی قدیمی (v1) و جدید (v2) روی همان داده مقایسه می‌شوند.
"""
import asyncio
import logging
from bisect import bisect_right

import config
from data import market
from data.context import HTF
from strategy.results import realized_r
from strategy.signals import analyze, htf_trend

log = logging.getLogger("backtest")

TF_MS = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}
WARMUP = 260
MAX_CANDLES = 6000


def _trend_series(htf_candles: list[dict]):
    ts = [c["t"] for c in htf_candles]
    cache: dict[int, str | None] = {}

    def at(t_ms: int, tf_ms: int, htf_ms: int):
        # آخرین کندل تایم‌فریم بالاتر که تا پایان کندل فعلی کاملاً بسته شده باشد
        idx = bisect_right(ts, t_ms + tf_ms - htf_ms) - 1
        if idx < 209:
            return None
        if idx not in cache:
            cache[idx] = htf_trend(htf_candles[max(0, idx - 299): idx + 1])
        return cache[idx]
    return at


def simulate(candles, tf, coin, mode, htf_candles=None, btc_htf_candles=None,
             fee=None, cooldown_h=None) -> list[dict]:
    """سیگنال‌های یک ارز را روی گذشته شبیه‌سازی می‌کند و لیست معاملات را برمی‌گرداند."""
    fee = config.BT_FEE if fee is None else fee
    cooldown_h = config.COOLDOWN_H if cooldown_h is None else cooldown_h
    tf_ms = TF_MS[tf]
    htf_tf = HTF.get(tf)
    htf_ms = TF_MS[htf_tf] if htf_tf else None
    htf_at = _trend_series(htf_candles) if htf_candles else None
    btc_at = _trend_series(btc_htf_candles) if btc_htf_candles and coin != "BTC" else None
    max_hold = 7 * 86_400_000 // tf_ms
    cool = int(cooldown_h * 3_600_000 // tf_ms)
    trades, i, n = [], WARMUP, len(candles)
    while i < n - 1:
        window = candles[max(0, i - 299): i + 1]
        t = candles[i]["t"]
        htf = htf_at(t, tf_ms, htf_ms) if (htf_at and htf_ms) else None
        regime = btc_at(t, tf_ms, htf_ms or TF_MS["1d"]) if btc_at else None
        try:
            an = analyze(window, "futures", coin, tf, config.MIN_SCORE,
                         htf=htf, regime=regime, mode=mode)
        except ValueError:
            i += 1
            continue
        sig = an.signal
        if not sig:
            i += 1
            continue
        long_ = sig["side"] == "LONG"
        entry, sl, tps = sig["entry"], sig["sl"], sig["tps"]
        risk_frac = abs(entry - sl) / entry
        hit, stop, status, k = 0, sl, "expired", min(n - 1, i + max_hold)
        for j in range(i + 1, min(n, i + 1 + max_hold)):
            hi, lo = candles[j]["h"], candles[j]["l"]
            if (lo <= stop) if long_ else (hi >= stop):      # استاپ اول (محتاطانه)
                status, k = ("be" if hit >= 1 else "sl"), j
                break
            while hit < 3 and ((hi >= tps[hit]) if long_ else (lo <= tps[hit])):
                hit += 1
                stop = entry
            if hit == 3:
                status, k = "tp3", j
                break
        else:
            k = min(n - 1, i + max_hold)
        r_gross = realized_r(status, hit)
        r_net = r_gross - (2 * fee / risk_frac if risk_frac else 0)
        trades.append({"coin": coin, "side": sig["side"], "t": t, "status": status, "hit": hit,
                       "r": r_gross, "r_net": r_net})
        i = k + 1 + (cool if status == "sl" else 0)
    return trades


def summarize_trades(trades: list[dict]) -> dict:
    counted = [x for x in trades if not (x["status"] == "expired" and x["hit"] == 0)]
    n = len(counted)
    out = {"n": n, "win": sum(1 for x in counted if x["hit"] >= 1),
           "r": sum(x["r"] for x in counted), "r_net": sum(x["r_net"] for x in counted)}
    for side in ("LONG", "SHORT"):
        sub = [x for x in counted if x["side"] == side]
        out[side] = (len(sub), sum(1 for x in sub if x["hit"] >= 1), sum(x["r_net"] for x in sub))
    streak = worst = 0
    for x in sorted(counted, key=lambda x: x["t"]):
        streak = streak + 1 if x["status"] == "sl" else 0
        worst = max(worst, streak)
    out["worst_streak"] = worst
    return out


def _line(name: str, s: dict) -> str:
    if not s["n"]:
        return f"<b>{name}</b>: هیچ سیگنالی نداد"
    wr = round(s["win"] / s["n"] * 100)
    avg = s["r_net"] / s["n"]
    lines = [f"<b>{name}</b>: {s['n']} سیگنال · برد {wr}٪ · خالص {s['r_net']:+.1f}R "
             f"(میانگین {avg:+.2f}R) · بدترین سری استاپ: {s['worst_streak']}"]
    for side in ("LONG", "SHORT"):
        c, w, r = s[side]
        if c:
            lines.append(f"   {side}: {c} · برد {round(w / c * 100)}٪ · {r:+.1f}R")
    return "\n".join(lines)


async def run(days: int, tf: str, progress=None) -> str:
    tf_ms = TF_MS[tf]
    total = min(days * 86_400_000 // tf_ms + 300, MAX_CANDLES)
    htf_tf = HTF.get(tf)
    htf_total = (total * tf_ms // TF_MS[htf_tf] + 300) if htf_tf else 0
    coins = config.CRYPTO_COINS
    data, htf_data = {}, {}
    for idx, coin in enumerate(coins):
        data[coin] = (await market.toobit_history(coin, "futures", tf, total))[:-1]
        if htf_tf:
            htf_data[coin] = (await market.toobit_history(coin, "futures", htf_tf, htf_total))[:-1]
        if progress:
            await progress(f"📥 دیتا {idx + 1}/{len(coins)}")
    btc_htf = htf_data.get("BTC")
    if htf_tf and btc_htf is None:
        btc_htf = (await market.toobit_history("BTC", "futures", htf_tf, htf_total))[:-1]

    results = {}
    for mode in ("v1", "v2"):
        trades = []
        for coin in coins:
            if len(data[coin]) < WARMUP + 20:
                continue
            trades += await asyncio.to_thread(
                simulate, data[coin], tf, coin, mode,
                htf_data.get(coin) if mode == "v2" else None,
                btc_htf if mode == "v2" else None)
        results[mode] = summarize_trades(trades)
        if progress:
            await progress(f"⚙️ {mode} تمام شد")

    got = min((len(v) for v in data.values()), default=0)
    real_days = got * tf_ms / 86_400_000
    out = [f"📈 <b>بک‌تست</b> · فیوچرز · {tf} · {len(coins)} ارز · حدود {real_days:.0f} روز داده",
           f"کارمزد فرضی: {config.BT_FEE * 100:.2f}٪ هر طرف · در یک کندل «استاپ اول» فرض شده\n",
           _line("v1 (قدیمی)", results["v1"]), "", _line("v2 (جدید)", results["v2"]), ""]
    v2 = results["v2"]
    if v2["n"] < 30:
        out.append("ℹ️ نمونه‌ی v2 کمه (کمتر از ۳۰ سیگنال)؛ نتیجه قابل اتکا نیست. بازه را بلندتر کنید "
                   "یا بذارید ربات چند هفته آزمایشی اجرا بشه.")
    elif v2["r_net"] <= 0:
        out.append("⚠️ v2 در این بازه بعد از کارمزد سودده نبوده. تا وقتی خالص مثبت نشه، سیگنال نفروشید.")
    else:
        out.append("✅ v2 در این بازه خالص مثبت بوده؛ ولی این فقط گذشته‌ست و تضمین آینده نیست. "
                   "قبل از فروش چند هفته نتیجه‌ی زنده را هم ببینید.")
    return "\n".join(out)
