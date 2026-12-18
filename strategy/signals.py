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
from i18n import Bi, tr
from .results import winrate

GATE_FA = {
    "htf": Bi("روند تایم‌فریم بالاتر موافق نیست", "Higher-timeframe trend disagrees"),
    "regime": Bi("جهت کلی بازار (BTC) خلاف این سمته", "Overall market (BTC) direction is against this side"),
    "adx": Bi("روند ضعیفه (بازار رنج)", "Weak trend (ranging market)"),
    "pullback": Bi("هنوز پولبک و کندل تأیید ورود کامل نشده", "Pullback and entry confirmation not complete yet"),
    "extended": Bi("قیمت از میانگین دور شده؛ تعقیب قیمت نمی‌کنیم", "Price is extended from the average; we don't chase"),
    "rsi": Bi("RSI خارج از محدوده‌ی مناسب ورود", "RSI is outside the good entry range"),
    "wide": Bi("حد ضرر منطقی پیدا نشد (نوسان زیاد)", "No sensible stop found (high volatility)"),
    "room": Bi("تا حمایت/مقاومت بعدی جای کافی نیست", "Not enough room to the next support/resistance"),
    "score": Bi("امتیاز به حد نصاب نرسیده", "Score below the threshold"),
    "spot": Bi("در اسپات فقط سیگنال خرید داریم", "Spot only gets buy signals"),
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
        L += 25; rl.append(Bi("قیمت بالای EMA200 (روند کلی صعودی)", "Price above EMA200 (overall uptrend)"))
    else:
        S += 25; rs.append(Bi("قیمت زیر EMA200 (روند کلی نزولی)", "Price below EMA200 (overall downtrend)"))

    if e20 > e50:
        L += 20; rl.append(Bi("EMA20 بالای EMA50", "EMA20 above EMA50"))
    else:
        S += 20; rs.append(Bi("EMA20 زیر EMA50", "EMA20 below EMA50"))

    if h_now > 0 and h_now > h_prev:
        L += 20; rl.append(Bi("مومنتوم MACD مثبت و رو به افزایش", "Positive and rising MACD momentum"))
    elif h_now < 0 and h_now < h_prev:
        S += 20; rs.append(Bi("مومنتوم MACD منفی و رو به کاهش", "Negative and falling MACD momentum"))
    elif h_now > 0:
        L += 10
    else:
        S += 10

    if 45 <= r <= 68:
        L += 15; rl.append(Bi(f"RSI سالم ({r:.0f})", f"Healthy RSI ({r:.0f})"))
    elif 32 <= r <= 55:
        S += 15; rs.append(Bi(f"RSI سالم برای فروش ({r:.0f})", f"Healthy RSI for selling ({r:.0f})"))
    if r > 75:
        L -= 15; rl.append(Bi(f"⚠️ RSI اشباع خرید ({r:.0f})", f"⚠️ RSI overbought ({r:.0f})"))
    if r < 25:
        S -= 15; rs.append(Bi(f"⚠️ RSI اشباع فروش ({r:.0f})", f"⚠️ RSI oversold ({r:.0f})"))

    avg_vol = sum(vols[-21:-1]) / 20 if market != "forex" else 0
    if avg_vol and last["v"] > avg_vol * 1.2:
        if last["c"] > last["o"]:
            L += 10; rl.append(Bi("حجم خرید بالاتر از میانگین", "Buy volume above average"))
        else:
            S += 10; rs.append(Bi("حجم فروش بالاتر از میانگین", "Sell volume above average"))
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
        trend = Bi("صعودی 📈", "Up 📈")
    elif price < e200 and e20 < e50:
        trend = Bi("نزولی 📉", "Down 📉")
    else:
        trend = Bi("رنج / نامشخص ↔️", "Ranging / unclear ↔️")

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

class _Lazy:
    """دیکشنری دوزبانه: d[key] بر اساس زبان فعلی برمی‌گرداند."""
    def __init__(self, d):
        self.d = d

    def __getitem__(self, k):
        fa, en = self.d[k]
        return tr(fa, en)

    def get(self, k, default=None):
        return self[k] if k in self.d else default


MARKET_FA = _Lazy({"spot": ("اسپات", "Spot"), "futures": ("فیوچرز", "Futures"), "forex": ("فارکس", "Forex")})
SIDE_FA = _Lazy({"LONG": ("🟢 LONG (خرید)", "🟢 LONG (buy)"), "SHORT": ("🔴 SHORT (فروش)", "🔴 SHORT (sell)")})
SIDE_SHORT = _Lazy({"LONG": ("🟢 LONG", "🟢 LONG"), "SHORT": ("🔴 SHORT", "🔴 SHORT")})


def disclaimer() -> str:
    return tr("<i>⚠️ توصیه مالی نیست؛ مدیریت سرمایه با خودتان.</i>",
              "<i>⚠️ Not financial advice; manage your own risk.</i>")


def sym_name(market: str, symbol: str) -> str:
    return symbol if market == "forex" else f"{symbol}/USDT"


def sum_line(s: dict) -> str:
    """تعداد · وین‌ریت · جمع R · جمع درصد سود/زیان (روی قیمت، بدون اهرم) · میانگین هر سیگنال."""
    pct, n = s.get("pct", 0.0), s["total"]
    avg = f" · {tr('میانگین', 'avg')} {ltr(f'{pct / n:+.2f}%')}" if n else ""
    return tr(f"{n} سیگنال · برد {ltr(str(winrate(s)) + '%')} · {r_str(s['r'])} · برایند {ltr(f'{pct:+.1f}%')}{avg}",
              f"{n} signals · win rate {ltr(str(winrate(s)) + '%')} · {r_str(s['r'])} · net {ltr(f'{pct:+.1f}%')}{avg}")


def stat_line(stats: dict, mk: str, days: int = 30) -> str:
    """یک خط وین‌ریت بازار برای زیر تحلیل‌ها و پیام سیگنال‌ها."""
    s = stats.get(mk)
    if not s or not s["total"]:
        return tr(f"📊 آمار {MARKET_FA[mk]}: هنوز سیگنال بسته‌شده‌ای نداریم",
                  f"📊 {MARKET_FA[mk]} stats: no closed signals yet")
    note = tr(" (نمونه‌ی کم)", " (small sample)") if s["total"] < 20 else ""
    return tr(f"📊 <b>نتیجه {days} روزه {MARKET_FA[mk]}</b>\n{sum_line(s)}{note}",
              f"📊 <b>{days}-day {MARKET_FA[mk]} results</b>\n{sum_line(s)}{note}")


def age_text(created) -> str:
    mins = int((datetime.now(timezone.utc) - created).total_seconds() // 60)
    if mins < 60:
        n = max(mins, 1)
        return tr(f"{n} دقیقه پیش", f"{n} min ago")
    if mins < 1440:
        return tr(f"{mins // 60} ساعت پیش", f"{mins // 60} h ago")
    return tr(f"{mins // 1440} روز پیش", f"{mins // 1440} d ago")


def sig_from_row(row) -> dict:
    """ساختن دیکشنری سیگنال از ردیف دیتابیس (مقادیر ثبت‌شده، نه قیمت لحظه‌ای)."""
    entry, sl = row["entry"], row["sl"]
    return {"side": row["side"], "entry": entry, "sl": sl,
            "tps": [row["tp1"], row["tp2"], row["tp3"]], "score": row["score"],
            "sl_pct": abs(entry - sl) / entry * 100, "leverage": row["leverage"]}


def format_signal_block(sig: dict, market: str, sid: int | None = None,
                        age: str | None = None, locked: bool = False) -> str:
    num = f" #{sid}" if sid else ""
    title = tr(f"سیگنال{num} · {SIDE_SHORT[sig['side']]}", f"Signal{num} · {SIDE_SHORT[sig['side']]}")
    sub = tr(f"💪 قدرت {sig['score']}/100  {bar(sig['score'])}", f"💪 Strength {sig['score']}/100  {bar(sig['score'])}") \
        + (f"\n🕒 {age}" if age else "")
    lev = None
    if market == "futures" and sig.get("leverage"):
        lev = tr(f"⚙️ اهرم: حداکثر {ltr(str(sig['leverage']) + 'x')} (ایزوله)",
                 f"⚙️ Leverage: max {ltr(str(sig['leverage']) + 'x')} (isolated)")
    if locked:
        rows = [tr("🎯 ورود  ▒▒▒▒▒▒", "🎯 Entry  ▒▒▒▒▒▒"), tr("🛑 استاپ  ▒▒▒▒▒▒", "🛑 Stop  ▒▒▒▒▒▒"),
                tr("✅ تارگت‌ها  ▒▒▒▒▒▒", "✅ Targets  ▒▒▒▒▒▒")]
        if lev:
            rows.append(lev)
        return page(head("🚨", title, sub), card(rows),
                    tr("🔒 <b>ورود، استاپ و تارگت‌ها فقط برای VIP</b>",
                       "🔒 <b>Entry, stop and targets are VIP only</b>"))
    rows = [tr(f"🎯 ورود:  {price(sig['entry'])}", f"🎯 Entry:  {price(sig['entry'])}"),
            tr(f"🛑 استاپ:  {price(sig['sl'])}  ({ltr('-' + format(sig['sl_pct'], '.2f') + '%')})",
               f"🛑 Stop:  {price(sig['sl'])}  ({ltr('-' + format(sig['sl_pct'], '.2f') + '%')})"),
            ""]
    rs = sig.get("rs") or (1, 2, 3)
    for i, t in enumerate(sig["tps"], 1):
        gain = abs(t - sig["entry"]) / sig["entry"] * 100
        rows.append(tr(f"✅ تارگت {i}:  {price(t)}  ({ltr(f'+{gain:.2f}%')} · {ltr(f'+{rs[i - 1]:.1f}R')})",
                       f"✅ Target {i}:  {price(t)}  ({ltr(f'+{gain:.2f}%')} · {ltr(f'+{rs[i - 1]:.1f}R')})"))
    if lev:
        L = sig["leverage"]
        t1 = abs(sig["tps"][0] - sig["entry"]) / sig["entry"] * 100 * L
        t3 = abs(sig["tps"][2] - sig["entry"]) / sig["entry"] * 100 * L
        rows += ["", lev,
                 tr(f"📊 با اهرم {ltr(str(L) + 'x')}: استاپ {ltr(f'-{sig['sl_pct'] * L:.1f}%')} · "
                    f"تارگت ۱ {ltr(f'+{t1:.1f}%')} · تارگت ۳ {ltr(f'+{t3:.1f}%')} (روی مارجین)",
                    f"📊 With {ltr(str(L) + 'x')}: stop {ltr(f'-{sig['sl_pct'] * L:.1f}%')} · "
                    f"target 1 {ltr(f'+{t1:.1f}%')} · target 3 {ltr(f'+{t3:.1f}%')} (on margin)")]
    return page(head("🚨", title, sub), card(rows),
                tr("📌 بعد از تارگت ۱، استاپ را روی نقطه‌ی ورود بگذارید (ریسک‌فری).",
                   "📌 After target 1, move your stop to the entry (risk-free)."))


def format_analysis(an: Analysis, locked: bool = False, stat_line: str | None = None,
                    sid: int | None = None, age: str | None = None, exch: str | None = None) -> str:
    sub = tr(f"{MARKET_FA[an.market]} · تایم‌فریم {an.tf}", f"{MARKET_FA[an.market]} · timeframe {an.tf}")
    if exch:
        sub += f" · {exch}"
    top = head("📊", f"{sym_name(an.market, an.symbol)}", sub)
    rows = [tr(f"💰 قیمت:  {price(an.price)}", f"💰 Price:  {price(an.price)}"),
            tr(f"📈 روند:  {tr(an.trend)}   ·   RSI {ltr(f'{an.rsi:.0f}')}",
               f"📈 Trend:  {tr(an.trend)}   ·   RSI {ltr(f'{an.rsi:.0f}')}")]
    if an.support:
        rows.append(tr(f"🟢 حمایت:  {price(an.support)}", f"🟢 Support:  {price(an.support)}"))
    if an.resistance:
        rows.append(tr(f"🔴 مقاومت:  {price(an.resistance)}", f"🔴 Resistance:  {price(an.resistance)}"))
    scores = [tr(f"🟢 خرید   {bar(an.long_score)}  <b>{an.long_score}</b>",
                 f"🟢 Buy   {bar(an.long_score)}  <b>{an.long_score}</b>"),
              tr(f"🔴 فروش   {bar(an.short_score)}  <b>{an.short_score}</b>",
                 f"🔴 Sell   {bar(an.short_score)}  <b>{an.short_score}</b>")]
    reasons = (an.reasons_long if an.long_score >= an.short_score else an.reasons_short)[:3]
    why = "\n".join(f"✔️ {tr(r)}" for r in reasons)
    if an.signal:
        verdict = format_signal_block(an.signal, an.market, sid, age, locked)
    else:
        reason = tr(GATE_FA.get(an.blocked or "", Bi("شرایط کامل نشده", "Conditions not met")))
        verdict = page(tr("⏸ <b>فعلاً سیگنال ورود نیست</b>", "⏸ <b>No entry signal for now</b>"),
                       f"❔ {reason}", tr("🧘 <i>صبر هم یه پوزیشنه.</i>", "🧘 <i>Waiting is a position too.</i>"))
    blocks = [top, card(rows), tr("⚖️ <b>امتیاز بازار</b>\n", "⚖️ <b>Market score</b>\n") + "\n".join(scores),
              why, verdict, stat_line, disclaimer()]
    return page(*blocks)


# ---------------- پیام رویدادها (تارگت / استاپ) ----------------
def _event_card(tag: str, side: str, mk: str, entry: float, exit_p: float | None, r: float,
                note: str | None = None, rp: float = 0.0, lev: int | None = None) -> str:
    rows = [f"{tag} · {SIDE_SHORT[side]} · {MARKET_FA[mk]}",
            tr(f"ورود {price(entry)}", f"Entry {price(entry)}")
            + ((tr("  ←  خروج ", "  ←  Exit ") + price(exit_p)) if exit_p else ""),
            tr(f"📐 نتیجه:  <b>{r_str(r)}</b> · <b>{ltr(f'{r * rp:+.2f}%')}</b>",
               f"📐 Result:  <b>{r_str(r)}</b> · <b>{ltr(f'{r * rp:+.2f}%')}</b>")]
    if lev and mk == "futures":
        rows.append(tr(f"⚙️ با اهرم {ltr(str(lev) + 'x')}: <b>{ltr(f'{r * rp * lev:+.1f}%')}</b> روی مارجین",
                       f"⚙️ With {ltr(str(lev) + 'x')}: <b>{ltr(f'{r * rp * lev:+.1f}%')}</b> on margin"))
    if note:
        rows.append(note)
    return card(rows)


def event_text(kind: str, s, r: float, price_now: float, n: int = 0, free: bool = False,
               target: float | None = None) -> str:
    """kind: sl / be / tp / tp3. free=True برای کاربر رایگانی که سیگنال قفل‌شده را دیده."""
    mk, side = s["market"], s["side"]
    nm = f"{sym_name(mk, s['symbol'])} #{s['id']}"
    rp = abs(s["entry"] - s["sl"]) / s["entry"] * 100 if s.get("sl") else 0.0
    lev = s.get("leverage")
    if kind == "sl":
        top = head("🛑", tr("حد ضرر خورد", "Stop loss hit"), nm)
        body = _event_card(nm, side, mk, s["entry"], price_now, r, rp=rp, lev=lev)
        tail = tr("💬 ضرر بخشی از بازیه؛ مدیریت سرمایه همین‌جا نجاتت می‌ده. نتایج، برد و باخت، شفاف ثبت می‌شه.",
                  "💬 Losses are part of the game; risk management saves you here. All results, wins and losses, are recorded transparently.")
    elif kind == "be":
        top = head("⚪️", tr(f"بعد از تارگت {n} ریسک‌فری بسته شد", f"Closed risk-free after target {n}"), nm)
        body = _event_card(nm, side, mk, s["entry"], price_now, r, rp=rp, lev=lev)
        tail = tr("🛡 سود بخشی گرفته شد و بقیه بدون ضرر بسته شد.",
                  "🛡 Partial profit was taken and the rest closed at breakeven.")
    elif kind == "tp3":
        top = head("🏆", tr("هر ۳ تارگت خورد!", "All 3 targets hit!"), nm)
        body = _event_card(nm, side, mk, s["entry"], price_now, r, rp=rp, lev=lev)
        tail = tr("🎉 سیگنال کامل بسته شد.", "🎉 Signal fully closed.")
    else:
        top = head("✅", tr(f"تارگت {n} خورد", f"Target {n} hit"), nm)
        rows = [f"{nm} · {SIDE_SHORT[side]}", tr(f"🎯 تارگت {n}:  {price(target)}", f"🎯 Target {n}:  {price(target)}"),
                tr(f"📐 سود این تارگت:  <b>{r_str(r if r else float(n))}</b> · <b>{ltr(f'+{abs(target - s['entry']) / s['entry'] * 100:.2f}%')}</b>",
                   f"📐 Profit at this target:  <b>{r_str(r if r else float(n))}</b> · <b>{ltr(f'+{abs(target - s['entry']) / s['entry'] * 100:.2f}%')}</b>")]
        body = card(rows)
        tail = tr("📌 استاپ را بیارید روی نقطه‌ی ورود (ریسک‌فری).", "📌 Move your stop to entry (risk-free).")
    if free:
        if kind in ("tp", "tp3"):
            tail += "\n" + tr("🔒 ورود و استاپ برات قفل بود؛ با VIP از اول همراهش باش.",
                              "🔒 Entry and stop were locked for you; go VIP to follow from the start.")
        top = top.replace(nm, tr(f"سیگنالی که دیده بودی · {nm}", f"The signal you viewed · {nm}"))
    return page(top, body, tail)
