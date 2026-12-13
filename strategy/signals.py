"""منطق تحلیل و سیگنال — بر پایه قانون (بدون هوش مصنوعی).

امتیازدهی ۰ تا ۱۰۰ برای خرید (لانگ) و فروش (شورت):
  روند بلندمدت (EMA200)        ۲۵
  ترتیب EMA20 > EMA50          ۲۰
  مومنتوم MACD                 ۲۰
  RSI در محدوده سالم            ۱۵
  حجم بالاتر از میانگین          ۱۰
  کندل آخر هم‌جهت               ۱۰
حد ضرر بر اساس ATR و تارگت‌ها بر اساس نسبت ریسک به ریوارد (1R/2R/3R).
"""
from dataclasses import dataclass, field

from .indicators import atr, ema, macd, rsi, swing_levels


@dataclass
class Analysis:
    market: str
    symbol: str
    tf: str
    price: float
    trend: str            # صعودی / نزولی / رنج
    rsi: float
    long_score: int
    short_score: int
    support: float | None
    resistance: float | None
    reasons_long: list[str] = field(default_factory=list)
    reasons_short: list[str] = field(default_factory=list)
    signal: dict | None = None   # side, entry, sl, tps, score, leverage


def analyze(candles: list[dict], market: str, symbol: str, tf: str,
            min_score: int = 70) -> Analysis:
    if len(candles) < 210:
        raise ValueError("کندل کافی نیست (حداقل ۲۱۰)")
    closes = [c["c"] for c in candles]
    vols = [c["v"] for c in candles]
    e20, e50, e200 = ema(closes, 20)[-1], ema(closes, 50)[-1], ema(closes, 200)[-1]
    r = rsi(closes)[-1]
    _, _, hist = macd(closes)
    h_now, h_prev = hist[-1], hist[-2]
    a = atr(candles)[-1]
    price = closes[-1]
    last = candles[-1]
    sup, res = swing_levels(candles)

    L, S = 0, 0
    rl, rs = [], []

    if price > e200:
        L += 25; rl.append("قیمت بالای EMA200 (روند کلی صعودی)")
    else:
        S += 25; rs.append("قیمت زیر EMA200 (روند کلی نزولی)")

    if e20 > e50:
        L += 20; rl.append("EMA20 بالای EMA50")
    else:
        S += 20; rs.append("EMA20 زیر EMA50")

    if h_now > 0 and h_now > h_prev:
        L += 20; rl.append("مومنتوم MACD مثبت و رو به افزایش")
    elif h_now < 0 and h_now < h_prev:
        S += 20; rs.append("مومنتوم MACD منفی و رو به افزایش")
    elif h_now > 0:
        L += 10
    else:
        S += 10

    if 45 <= r <= 68:
        L += 15; rl.append(f"RSI سالم ({r:.0f})")
    elif 32 <= r <= 55:
        S += 15; rs.append(f"RSI سالم برای فروش ({r:.0f})")
    if r > 75:
        L -= 15; rl.append(f"⚠️ RSI اشباع خرید ({r:.0f})")
    if r < 25:
        S -= 15; rs.append(f"⚠️ RSI اشباع فروش ({r:.0f})")

    avg_vol = sum(vols[-21:-1]) / 20 if market != "forex" else 0
    if avg_vol and last["v"] > avg_vol * 1.2:
        if last["c"] > last["o"]:
            L += 10; rl.append("حجم خرید بالاتر از میانگین")
        else:
            S += 10; rs.append("حجم فروش بالاتر از میانگین")
    elif market == "forex":
        # فارکس حجم واقعی ندارد؛ امتیاز را به کندل آخر می‌دهیم
        if last["c"] > last["o"]:
            L += 5
        else:
            S += 5

    if last["c"] > last["o"]:
        L += 10
    else:
        S += 10

    L, S = max(0, min(L, 100)), max(0, min(S, 100))

    if price > e200 and e20 > e50:
        trend = "صعودی 📈"
    elif price < e200 and e20 < e50:
        trend = "نزولی 📉"
    else:
        trend = "رنج / نامشخص ↔️"

    an = Analysis(market, symbol, tf, price, trend, r, L, S, sup, res, rl, rs)

    side = None
    if L >= min_score and L > S:
        side = "LONG"
    elif S >= min_score and S > L and market != "spot":   # در اسپات فقط خرید
        side = "SHORT"

    if side:
        risk = a * 1.5
        if side == "LONG":
            sl = price - risk
            if sup and price - risk * 2 < sup < price:
                sl = min(sl, sup - a * 0.3)      # استاپ زیر حمایت
            r_ = price - sl
            tps = [price + r_ * k for k in (1, 2, 3)]
        else:
            sl = price + risk
            if res and price < res < price + risk * 2:
                sl = max(sl, res + a * 0.3)
            r_ = sl - price
            tps = [price - r_ * k for k in (1, 2, 3)]
        sl_pct = r_ / price * 100
        lev = None
        if market == "futures":
            # اهرمی که با آن، خوردن استاپ حدود ۱۰٪ مارجین باشد؛ سقف ۱۰
            lev = max(1, min(10, int(10 / sl_pct))) if sl_pct else 1
        an.signal = {"side": side, "entry": price, "sl": sl, "tps": tps,
                     "score": L if side == "LONG" else S, "sl_pct": sl_pct, "leverage": lev}
    return an


# ---------------- قالب پیام ----------------
def fmt(x: float) -> str:
    if x >= 1000:
        return f"{x:,.2f}"
    if x >= 10:
        return f"{x:.4f}".rstrip("0").rstrip(".")
    if x >= 1:
        return f"{x:.5f}".rstrip("0").rstrip(".")
    return f"{x:.8f}".rstrip("0").rstrip(".")


MARKET_FA = {"spot": "اسپات", "futures": "فیوچرز", "forex": "فارکس"}


def format_analysis(an: Analysis) -> str:
    sym = an.symbol if an.market == "forex" else f"{an.symbol}/USDT"
    lines = [
        f"📊 <b>تحلیل {sym}</b> | {MARKET_FA[an.market]} | تایم‌فریم {an.tf}",
        "",
        f"💰 قیمت: <code>{fmt(an.price)}</code>",
        f"🧭 روند: {an.trend}",
        f"📈 RSI: {an.rsi:.1f}",
    ]
    if an.support:
        lines.append(f"🟢 حمایت نزدیک: <code>{fmt(an.support)}</code>")
    if an.resistance:
        lines.append(f"🔴 مقاومت نزدیک: <code>{fmt(an.resistance)}</code>")
    lines += ["", f"امتیاز خرید: <b>{an.long_score}</b>/100   امتیاز فروش: <b>{an.short_score}</b>/100"]
    reasons = an.reasons_long if an.long_score >= an.short_score else an.reasons_short
    if reasons:
        lines.append("")
        lines += [f"• {x}" for x in reasons]
    lines.append("")
    if an.signal:
        lines.append(format_signal_block(an.signal, an.market))
    else:
        lines.append("⏸ <b>فعلاً سیگنال ورود نیست</b> — شرایط به حد نصاب نرسیده. صبر بهترین پوزیشن است.")
    lines += ["", "⚠️ <i>این تحلیل خودکار است و توصیه مالی نیست. مدیریت سرمایه با خودتان.</i>"]
    return "\n".join(lines)


def format_signal_block(sig: dict, market: str) -> str:
    emoji = "🟢 LONG (خرید)" if sig["side"] == "LONG" else "🔴 SHORT (فروش)"
    out = [
        f"🚨 <b>سیگنال: {emoji}</b>   قدرت: {sig['score']}/100",
        f"🎯 ورود: <code>{fmt(sig['entry'])}</code>",
        f"🛑 حد ضرر: <code>{fmt(sig['sl'])}</code>  ({sig['sl_pct']:.2f}%)",
    ]
    for i, tp in enumerate(sig["tps"], 1):
        out.append(f"✅ تارگت {i}: <code>{fmt(tp)}</code>")
    if market == "futures" and sig.get("leverage"):
        out.append(f"⚙️ اهرم پیشنهادی: حداکثر {sig['leverage']}x (ایزوله)")
    out.append("📌 بعد از تارگت ۱، استاپ را به نقطه ورود ببرید.")
    return "\n".join(out)
