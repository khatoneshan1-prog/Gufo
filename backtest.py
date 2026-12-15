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
from strategy.targets import structural_targets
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


def _resolve(candles, i, sig, n, max_hold, fee, coin):
    """نتیجه‌ی یک سیگنال روی کندل‌های بعد از i؛ (معامله, اندیس کندل خروج)."""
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
    r_gross = realized_r(status, hit, sig.get("rs"))
    r_net = r_gross - (2 * fee / risk_frac if risk_frac else 0)
    return {"coin": coin, "side": sig["side"], "t": candles[i]["t"], "status": status, "hit": hit,
            "r": r_gross, "r_net": r_net}, k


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
        trade, k = _resolve(candles, i, sig, n, max_hold, fee, coin)
        trades.append(trade)
        i = k + 1 + (cool if trade["status"] == "sl" else 0)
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


# ---------------- آزمایشگاه: مقایسه‌ی چند استراتژی ----------------
def simulate_lab(ctx, tf, coin, name, htf_candles=None, fee=None, cooldown_h=None,
                 struct=False) -> list[dict]:
    """اجرای یک آشکارساز lab روی ارز؛ اگر htf_candles بدهیم فقط سیگنال هم‌جهت روند بالاتر می‌ماند."""
    from strategy.lab import LAB
    fee = config.BT_FEE if fee is None else fee
    cooldown_h = config.COOLDOWN_H if cooldown_h is None else cooldown_h
    det = LAB[name]
    candles, n = ctx.c, ctx.n
    tf_ms = TF_MS[tf]
    htf_tf = HTF.get(tf)
    htf_ms = TF_MS[htf_tf] if htf_tf else None
    htf_at = _trend_series(htf_candles) if htf_candles else None
    max_hold = 7 * 86_400_000 // tf_ms
    cool = int(cooldown_h * 3_600_000 // tf_ms)
    trades, i = [], WARMUP
    while i < n - 1:
        sig = det(ctx, i)
        if sig and htf_at and htf_ms:
            want = "up" if sig["side"] == "LONG" else "down"
            if htf_at(candles[i]["t"], tf_ms, htf_ms) != want:
                sig = None
        if not sig:
            i += 1
            continue
        if struct:
            sig = structural_targets(ctx, i, sig)
        trade, k = _resolve(candles, i, sig, n, max_hold, fee, coin)
        trades.append(trade)
        i = k + 1 + (cool if trade["status"] == "sl" else 0)
    return trades


def lab_row(trades: list[dict], split_t: int) -> dict:
    counted = [x for x in trades if not (x["status"] == "expired" and x["hit"] == 0)]

    def avg(xs):
        return sum(x["r_net"] for x in xs) / len(xs) if xs else None
    first = [x for x in counted if x["t"] < split_t]
    second = [x for x in counted if x["t"] >= split_t]
    n = len(counted)
    t = None
    if n >= 5:
        m = sum(x["r_net"] for x in counted) / n
        var = sum((x["r_net"] - m) ** 2 for x in counted) / (n - 1)
        t = m / ((var / n) ** 0.5) if var > 0 else None
    side = {}
    for sd in ("LONG", "SHORT"):
        sub = [x for x in counted if x["side"] == sd]
        side[sd] = (len(sub), avg(sub))
    return {"side": side, "t": t, "n": n, "win": round(100 * sum(1 for x in counted if x["hit"] >= 1) / n) if n else 0,
            "net": sum(x["r_net"] for x in counted), "avg": avg(counted),
            "a1": avg(first), "a2": avg(second), "n1": len(first), "n2": len(second)}


def lab_verdict(r: dict, delta: float | None = None) -> str:
    """✅ فقط با شواهد قوی: چون ده‌ها روش سنجیده می‌شود، آستانه‌ی t بالاتر از معمول است."""
    if r["n"] < 40 or r["avg"] is None:
        return "❔"
    both = (r["a1"] or 0) > 0 and (r["a2"] or 0) > 0
    t = r.get("t") or 0
    good = None
    if r["avg"] > 0.05 and both and t >= 3:
        good = "✅"
    elif r["avg"] > 0 and both and t >= 2:
        good = "🔶"
    if good:
        # باید از ورود تصادفی هم‌فیلتر بهتر باشد؛ وگرنه سود از فیلتر/بازار است نه روش
        return good if (delta is None or delta > 0.05) else "🟠"
    if r["avg"] > 0:
        return "🟡"
    return "❌"


async def run_lab(days: int, tf: str, progress=None) -> str:
    from strategy.lab import LAB, NAMES_FA, Ctx
    from ui import ltr, rtl

    def r_str(x):
        return ltr(f"{x:+.2f}R")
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
    usable = [c for c in coins if len(data[c]) >= WARMUP + 20]
    ctxs = {c: Ctx(data[c], seed=k + 1) for k, c in enumerate(usable)}
    t0 = min(data[c][0]["t"] for c in usable)
    t1 = max(data[c][-1]["t"] for c in usable)
    split_t = t0 + int(0.6 * (t1 - t0))

    rows = []                       # (برچسب، آمار، نام، فیلتر روند؟، تارگت ساختاری؟)
    variants = [(n, h, False) for n in LAB for h in (False, True)]
    variants += [(n, h, True) for n in ("brk", "tl", "rand") for h in (False, True)]
    for name, use_htf, struct in variants:
        trades = []
        for c in usable:
            trades += await asyncio.to_thread(
                simulate_lab, ctxs[c], tf, c, name, htf_data.get(c) if use_htf else None, None, None, struct)
        label = NAMES_FA[name] + (" + روند بالاتر" if use_htf else "") + (" + تارگت ساختاری" if struct else "")
        rows.append((label, lab_row(trades, split_t), name, use_htf, struct))
        if progress:
            await progress(f"⚙️ {label}")
    base = []
    for c in usable:
        base += await asyncio.to_thread(simulate, data[c], tf, c, "v2", htf_data.get(c), None)
    rows.append(("v2 فعلی ربات", lab_row(base, split_t), "v2", True, False))
    baseline = {(h, st): next((r["avg"] for _, r, n, uh, us in rows if n == "rand" and uh == h and us == st), None)
                for h in (False, True) for st in (False, True)}
    for _, r, n, uh, us in rows:
        b = baseline.get((uh, us))
        r["delta"] = (r["avg"] - b) if (r["avg"] is not None and b is not None) else None
    # مقایسه‌ی مستقیم تارگت فعلی با ساختاری (روی ورود یکسان)
    cmp_lines = []
    idx = {(n, uh, us): r for _, r, n, uh, us in rows}
    for n in ("brk", "tl", "rand"):
        for h in (False, True):
            a_, b_ = idx.get((n, h, False)), idx.get((n, h, True))
            if a_ and b_ and a_["n"] and b_["n"]:
                cmp_lines.append(f"▫️ {NAMES_FA[n]}{' + روند' if h else ''}: فعلی {r_str(a_['avg'])} "
                                 f"(برد {a_['win']}٪) ← ساختاری {r_str(b_['avg'])} (برد {b_['win']}٪)")
    rows = [(lb, r) for lb, r, _, _, _ in rows]

    rows.sort(key=lambda x: (x[1]["avg"] if x[1]["avg"] is not None else -9), reverse=True)
    real_days = min(len(data[c]) for c in usable) * tf_ms / 86_400_000
    out = [f"🧪 <b>آزمایشگاه استراتژی</b> · فیوچرز · {tf} · {len(usable)} ارز · {real_days:.0f} روز",
           f"{len(rows)} روش · کارمزد {config.BT_FEE * 100:.2f}٪ هر طرف",
           "هر ردیف: تعداد · برد · میانگین R خالص · t · نیمه‌ی اول ← دوم\n"]
    for label, r in rows:
        if not r["n"]:
            out.append(f"❔ <b>{label}</b>: سیگنالی نداد")
            continue
        h1 = r_str(r["a1"]) if r["a1"] is not None else "-"
        h2 = r_str(r["a2"]) if r["a2"] is not None else "-"
        t = f"{r['t']:+.1f}" if r.get("t") is not None else "-"
        ls = " · ".join(f"{k[0]} {v[0]}→{r_str(v[1])}" for k, v in r["side"].items() if v[0])
        dl = f" · Δ{r_str(r['delta'])}" if r.get("delta") is not None else ""
        out.append(f"{lab_verdict(r, r.get('delta'))} <b>{label}</b>\n    {r['n']} · {r['win']}٪ · "
                   f"{r_str(r['avg'])} · t={ltr(t)}{dl}\n    {h1} ← {h2} · {ls}")
    if cmp_lines:
        out += ["", "<b>🎯 تارگت فعلی ← ساختاری (ورود یکسان)</b>"] + cmp_lines
    good = [lb for lb, r in rows if lab_verdict(r, r.get("delta")) in ("✅", "🔶")]
    out += ["",
            "✅ قوی (میانگین مثبت، هر دو نیمه مثبت، t ≥ 3، ≥۴۰ معامله) · 🔶 امیدوارکننده (t ≥ 2) · "
            "🟠 مثبت ولی از «تصادفی هم‌فیلتر» بهتر نیست (سود از فیلتر/بازاره) · "
            "🟡 فقط کل مثبت · ❌ منفی · ❔ نمونه کم  ·  Δ = اختلاف با «تصادفی» هم‌فیلتر",
            f"🧮 چون {len(rows)} روش را روی یک داده سنجیدیم، چند تا شانسی مثبت می‌شن؛ t بالای ۳ لازمه. "
            "«تصادفی» مبنای مقایسه است.",
            ("🎯 کاندیدها: " + "، ".join(good)) if good else "🎯 هیچ روشی شواهد قوی نداشت."]
    return rtl("\n".join(out))
