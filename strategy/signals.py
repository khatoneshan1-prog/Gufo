"""منطق تحلیل و سیگنال — بر پایه قانون (بدون هوش مصنوعی).

امتیازدهی ۰ تا ۱۰۰ برای خرید (لانگ) و فروش (شورت):
  روند بلندمدت (EMA200) ۲۵ · ترتیب EMA20/50 ۲۰ · مومنتوم MACD ۲۰ · RSI ۱۵ · حجم ۱۰ · کندل آخر ۱۰

نسخه‌ی ۲ (mode="v2")، علاوه بر امتیاز، سیگنال را فقط وقتی می‌دهد که همه‌ی فیلترها پاس شوند:
  ۱. روند تایم‌فریم بالاتر هم‌جهت باشد (مثلاً برای ۱ ساعته: ۴ ساعته)
  ۲. بازار کلی (BTC) خلاف جهت نباشد (برای آلت‌کوین‌ها)
  ۳. روند قوی باشد (ADX ≥ ۲۰)، نه بازار رنج
  ۴. ورود بعد از پولبک به EMA20 با کندل تأیید، نه تعقیب قیمت وسط حرکت
  ۵. RSI در محدوده‌ی سالم
  ۶. حد ضرر پشت آخرین سوینگ (حداقل ۱٫۵ ATR، حداکثر ۳ ATR)
  ۷. تا نزدیک‌ترین حمایت/مقاومت حداقل ۱R جا باشد (تارگت ۱ بلاک نشود)
نسخه‌ی ۱ (mode="v1") همان منطق قدیمی است و فقط برای مقایسه در بک‌تست مانده.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .indicators import adx_last, atr, ema, macd, rsi, swing_levels
from .results import winrate

GATE_FA = {
    "htf": "روند تایم‌فریم بالاتر موافق نیست",
    "regime": "جهت کلی بازار (BTC) خلاف این سمته",
    "adx": "روند ضعیفه (بازار رنج)",
    "pullback": "هنوز پولبک و کندل تأیید ورود کامل نشده",
    "extended": "قیمت از میانگین دور شده؛ تعقیب قیمت نمی‌کنیم",
    "rsi": "RSI خارج از محدوده‌ی مناسب ورود",
    "wide": "حد ضرر منطقی پیدا نشد (نوسان زیاد)",
    "room": "تا حمایت/مقاومت بعدی جای کافی نیست",
    "score": "امتیاز به حد نصاب نرسیده",
    "spot": "در اسپات فقط سیگنال خرید داریم",
}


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
    blocked: str | None = None   # کلید دلیل نیامدن سیگنال (GATE_FA)


def htf_trend(candles: list[dict]) -> str | None:
    """روند یک سری کندل (معمولاً تایم‌فریم بالاتر): up / down / flat."""
    if len(candles) < 210:
        return None
    closes = [c["c"] for c in candles]
    e20, e50, e200 = ema(closes, 20)[-1], ema(closes, 50)[-1], ema(closes, 200)[-1]
    price = closes[-1]
    if price > e200 and e20 > e50:
        return "up"
    if price < e200 and e20 < e50:
        return "down"
    return "flat"


def _build(side, price, sl, risk, score, market):
    sign = 1 if side == "LONG" else -1
    tps = [price + sign * risk * k for k in (1, 2, 3)]
    sl_pct = risk / price * 100
    lev = None
    if market == "futures":
        # اهرمی که با آن، خوردن استاپ حدود ۱۰٪ مارجین باشد؛ سقف ۱۰
        lev = max(1, min(10, int(10 / sl_pct))) if sl_pct else 1
    return {"side": side, "entry": price, "sl": sl, "tps": tps,
            "score": score, "sl_pct": sl_pct, "leverage": lev}


def _signal_v1(side, price, a, sup, res, score, market):
    risk = a * 1.5
    if side == "LONG":
        sl = price - risk
        if sup and price - risk * 2 < sup < price:
            sl = min(sl, sup - a * 0.3)      # استاپ زیر حمایت
        r_ = price - sl
    else:
        sl = price + risk
        if res and price < res < price + risk * 2:
            sl = max(sl, res + a * 0.3)
        r_ = sl - price
    return _build(side, price, sl, r_, score, market), None


def _signal_v2(side, candles, price, a, e20, r, sup, res, score, market, htf, regime, symbol):
    long_ = side == "LONG"
    if htf is not None and htf != ("up" if long_ else "down"):
        return None, "htf"
    if regime and symbol != "BTC" and market != "forex" and regime == ("down" if long_ else "up"):
        return None, "regime"
    adx_v = adx_last(candles)
    if adx_v is not None and adx_v < 20:
        return None, "adx"
    last, prev = candles[-1], candles[-2]
    recent = candles[-7:-1]
    if long_:
        touched = min(c["l"] for c in recent) <= e20 + 0.25 * a
        trigger = last["c"] > e20 and last["c"] > last["o"] and last["c"] > prev["c"]
    else:
        touched = max(c["h"] for c in recent) >= e20 - 0.25 * a
        trigger = last["c"] < e20 and last["c"] < last["o"] and last["c"] < prev["c"]
    if not (touched and trigger):
        return None, "pullback"
    if abs(price - e20) > 1.2 * a:
        return None, "extended"
    if not ((45 <= r <= 65) if long_ else (35 <= r <= 55)):
        return None, "rsi"
    if long_:
        sl = min(min(c["l"] for c in candles[-6:]) - 0.3 * a, price - 1.5 * a)
        risk = price - sl
    else:
        sl = max(max(c["h"] for c in candles[-6:]) + 0.3 * a, price + 1.5 * a)
        risk = sl - price
    if risk > 3 * a:
        return None, "wide"
    if long_ and res and res - price < risk:
        return None, "room"
    if not long_ and sup and price - sup < risk:
        return None, "room"
    return _build(side, price, sl, risk, score, market), None


def analyze(candles: list[dict], market: str, symbol: str, tf: str,
            min_score: int = 70, htf: str | None = None, regime: str | None = None,
            mode: str = "v2") -> Analysis:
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
        S += 20; rs.append("مومنتوم MACD منفی و رو به کاهش")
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

    side = "LONG" if L >= S else "SHORT"
    score = L if side == "LONG" else S
    if score < min_score or (mode == "v1" and L == S):
        an.blocked = "score"
        return an
    if market == "spot" and side == "SHORT":      # در اسپات فقط خرید
        an.blocked = "spot"
        return an

    if mode == "v1":
        an.signal, an.blocked = _signal_v1(side, price, a, sup, res, score, market)
    else:
        an.signal, an.blocked = _signal_v2(side, candles, price, a, e20, r, sup, res, score,
                                           market, htf, regime, symbol)
    return an


# ---------------- قالب پیام ----------------
from ui import LRM, RLM, SEP, bar, card, fmt, head, ltr, page, price, r_str, rtl  # noqa: E402,F401

MARKET_FA = {"spot": "اسپات", "futures": "فیوچرز", "forex": "فارکس"}
SIDE_FA = {"LONG": "🟢 LONG (خرید)", "SHORT": "🔴 SHORT (فروش)"}
SIDE_SHORT = {"LONG": "🟢 LONG", "SHORT": "🔴 SHORT"}
DISCLAIMER = "<i>⚠️ توصیه مالی نیست؛ مدیریت سرمایه با خودتان.</i>"


def sym_name(market: str, symbol: str) -> str:
    return symbol if market == "forex" else f"{symbol}/USDT"


def sum_line(s: dict) -> str:
    return f"{s['total']} سیگنال · برد {ltr(str(winrate(s)) + '%')} · {r_str(s['r'])}"


def stat_line(stats: dict, mk: str, days: int = 30) -> str:
    """یک خط وین‌ریت بازار برای زیر تحلیل‌ها و پیام سیگنال‌ها."""
    s = stats.get(mk)
    if not s or not s["total"]:
        return f"📊 آمار {MARKET_FA[mk]}: هنوز سیگنال بسته‌شده‌ای نداریم"
    note = " (نمونه‌ی کم)" if s["total"] < 20 else ""
    return f"📊 <b>نتیجه {days} روزه {MARKET_FA[mk]}</b>\n{sum_line(s)}{note}"


def age_text(created) -> str:
    mins = int((datetime.now(timezone.utc) - created).total_seconds() // 60)
    if mins < 60:
        return f"{max(mins, 1)} دقیقه پیش"
    if mins < 1440:
        return f"{mins // 60} ساعت پیش"
    return f"{mins // 1440} روز پیش"


def sig_from_row(row) -> dict:
    """ساختن دیکشنری سیگنال از ردیف دیتابیس (مقادیر ثبت‌شده، نه قیمت لحظه‌ای)."""
    entry, sl = row["entry"], row["sl"]
    return {"side": row["side"], "entry": entry, "sl": sl,
            "tps": [row["tp1"], row["tp2"], row["tp3"]], "score": row["score"],
            "sl_pct": abs(entry - sl) / entry * 100, "leverage": row["leverage"]}


def format_signal_block(sig: dict, market: str, sid: int | None = None,
                        age: str | None = None, locked: bool = False) -> str:
    title = f"سیگنال{f' #{sid}' if sid else ''} · {SIDE_SHORT[sig['side']]}"
    sub = f"💪 قدرت {sig['score']}/100  {bar(sig['score'])}" + (f"\n🕒 {age}" if age else "")
    lev = None
    if market == "futures" and sig.get("leverage"):
        lev = f"⚙️ اهرم: حداکثر {ltr(str(sig['leverage']) + 'x')} (ایزوله)"
    if locked:
        rows = ["🎯 ورود  ▒▒▒▒▒▒", "🛑 استاپ  ▒▒▒▒▒▒", "✅ تارگت‌ها  ▒▒▒▒▒▒"]
        if lev:
            rows.append(lev)
        return page(head("🚨", title, sub), card(rows),
                    "🔒 <b>ورود، استاپ و تارگت‌ها فقط برای VIP</b>")
    rows = [f"🎯 ورود:  {price(sig['entry'])}",
            f"🛑 استاپ:  {price(sig['sl'])}  ({ltr('-' + format(sig['sl_pct'], '.2f') + '%')})",
            ""]
    rs = sig.get("rs") or (1, 2, 3)
    for i, t in enumerate(sig["tps"], 1):
        rows.append(f"✅ تارگت {i}:  {price(t)}  ({ltr(f'+{rs[i - 1]:.1f}R')})")
    if lev:
        rows += ["", lev]
    return page(head("🚨", title, sub), card(rows),
                "📌 بعد از تارگت ۱، استاپ را روی نقطه‌ی ورود بگذارید (ریسک‌فری).")


def format_analysis(an: Analysis, locked: bool = False, stat_line: str | None = None,
                    sid: int | None = None, age: str | None = None) -> str:
    top = head("📊", f"{sym_name(an.market, an.symbol)}",
               f"{MARKET_FA[an.market]} · تایم‌فریم {an.tf}")
    rows = [f"💰 قیمت:  {price(an.price)}",
            f"📈 روند:  {an.trend}   ·   RSI {ltr(f'{an.rsi:.0f}')}"]
    if an.support:
        rows.append(f"🟢 حمایت:  {price(an.support)}")
    if an.resistance:
        rows.append(f"🔴 مقاومت:  {price(an.resistance)}")
    scores = [f"🟢 خرید   {bar(an.long_score)}  <b>{an.long_score}</b>",
              f"🔴 فروش   {bar(an.short_score)}  <b>{an.short_score}</b>"]
    reasons = (an.reasons_long if an.long_score >= an.short_score else an.reasons_short)[:3]
    why = "\n".join(f"✔️ {r}" for r in reasons)
    if an.signal:
        verdict = format_signal_block(an.signal, an.market, sid, age, locked)
    else:
        reason = GATE_FA.get(an.blocked or "", "شرایط کامل نشده")
        verdict = page("⏸ <b>فعلاً سیگنال ورود نیست</b>", f"❔ {reason}",
                       "🧘 <i>صبر هم یه پوزیشنه.</i>")
    blocks = [top, card(rows), "⚖️ <b>امتیاز بازار</b>\n" + "\n".join(scores), why, verdict, stat_line,
              DISCLAIMER]
    return page(*blocks)


# ---------------- پیام رویدادها (تارگت / استاپ) ----------------
def _event_card(tag: str, side: str, mk: str, entry: float, exit_p: float | None, r: float,
                note: str | None = None) -> str:
    rows = [f"{tag} · {SIDE_SHORT[side]} · {MARKET_FA[mk]}",
            f"ورود {price(entry)}" + (f"  ←  خروج {price(exit_p)}" if exit_p else ""),
            f"📐 نتیجه:  <b>{r_str(r)}</b>"]
    if note:
        rows.append(note)
    return card(rows)


def event_text(kind: str, s, r: float, price_now: float, n: int = 0, free: bool = False,
               target: float | None = None) -> str:
    """kind: sl / be / tp / tp3. free=True برای کاربر رایگانی که سیگنال قفل‌شده را دیده."""
    mk, side = s["market"], s["side"]
    nm = f"{sym_name(mk, s['symbol'])} #{s['id']}"
    if kind == "sl":
        top = head("🛑", "حد ضرر خورد", nm)
        body = _event_card(nm, side, mk, s["entry"], price_now, r)
        tail = "💬 ضرر بخشی از بازیه؛ مدیریت سرمایه همین‌جا نجاتت می‌ده. نتایج، برد و باخت، شفاف ثبت می‌شه."
    elif kind == "be":
        top = head("⚪️", f"بعد از تارگت {n} ریسک‌فری بسته شد", nm)
        body = _event_card(nm, side, mk, s["entry"], price_now, r)
        tail = "🛡 سود بخشی گرفته شد و بقیه بدون ضرر بسته شد."
    elif kind == "tp3":
        top = head("🏆", "هر ۳ تارگت خورد!", nm)
        body = _event_card(nm, side, mk, s["entry"], price_now, r)
        tail = "🎉 سیگنال کامل بسته شد."
    else:
        top = head("✅", f"تارگت {n} خورد", nm)
        rows = [f"{nm} · {SIDE_SHORT[side]}", f"🎯 تارگت {n}:  {price(target)}",
                f"📐 سود این تارگت:  <b>{r_str(r if r else float(n))}</b>"]
        body = card(rows)
        tail = "📌 استاپ را بیارید روی نقطه‌ی ورود (ریسک‌فری)."
    if free:
        if kind in ("tp", "tp3"):
            tail += "\n🔒 ورود و استاپ برات قفل بود؛ با VIP از اول همراهش باش."
        top = top.replace(nm, f"سیگنالی که دیده بودی · {nm}")
    return page(top, body, tail)
