"""استراتژی‌های بیشتر برای آزمایشگاه (کلاسیک‌ها): شکست، میانگین‌متحرک، اندیکاتورها و الگوها.
همه علّی‌اند (فقط کندل‌های ≤ i) و با همان هندسه‌ی استاپ/تارگت lab.py ساخته می‌شوند."""
from .indicators import ema, macd, rsi
from .lab import Ctx, _bear, _bull, _mk


def X(ctx: Ctx) -> dict:
    """اندیکاتورهای یک‌بارِ هر ارز."""
    d = ctx.__dict__.get("x")
    if d:
        return d
    c = ctx.c
    n = ctx.n
    closes = [x["c"] for x in c]
    line, sig, hist = macd(closes)
    mid, up, lo, bw = [None] * n, [None] * n, [None] * n, [None] * n
    s = sq = 0.0
    for i in range(n):
        s += closes[i]
        sq += closes[i] ** 2
        if i >= 20:
            s -= closes[i - 20]
            sq -= closes[i - 20] ** 2
        if i >= 19:
            m = s / 20
            sd = max(sq / 20 - m * m, 0) ** 0.5
            mid[i], up[i], lo[i] = m, m + 2 * sd, m - 2 * sd
            bw[i] = (4 * sd) / m if m else None
    vavg = [None] * n
    vs = 0.0
    for i in range(n):
        if i >= 20:
            vavg[i] = vs / 20
            vs -= c[i - 20]["v"]
        vs += c[i]["v"]
    # ایچیموکو
    tenkan, kijun, s52 = [None] * n, [None] * n, [None] * n
    for i in range(52, n):
        tenkan[i] = (max(x["h"] for x in c[i - 8:i + 1]) + min(x["l"] for x in c[i - 8:i + 1])) / 2
        kijun[i] = (max(x["h"] for x in c[i - 25:i + 1]) + min(x["l"] for x in c[i - 25:i + 1])) / 2
        s52[i] = (max(x["h"] for x in c[i - 51:i + 1]) + min(x["l"] for x in c[i - 51:i + 1])) / 2
    # سوپرترند (ATR14، ضریب ۳)
    st_dir, st_line = [0] * n, [None] * n
    fu = fl = None
    for i in range(n):
        a = ctx.atr[i]
        if a is None:
            continue
        hl2 = (c[i]["h"] + c[i]["l"]) / 2
        bu, bl = hl2 + 3 * a, hl2 - 3 * a
        pc = c[i - 1]["c"]
        fu = bu if (fu is None or bu < fu or pc > fu) else fu
        fl = bl if (fl is None or bl > fl or pc < fl) else fl
        prev = st_dir[i - 1] or 1
        if prev == 1:
            st_dir[i] = -1 if c[i]["c"] < fl else 1
        else:
            st_dir[i] = 1 if c[i]["c"] > fu else -1
        st_line[i] = fl if st_dir[i] == 1 else fu
    d = {"e20": ema(closes, 20), "e50": ema(closes, 50), "e200": ema(closes, 200),
         "rsi": rsi(closes), "line": line, "sig": sig, "hist": hist,
         "mid": mid, "up": up, "lo": lo, "bw": bw, "vavg": vavg,
         "tenkan": tenkan, "kijun": kijun, "s52": s52, "st_dir": st_dir, "st_line": st_line}
    ctx.x = d
    return d


def _a(ctx, i):
    return ctx.atr[i]


def det_brk(ctx, i):
    c, a = ctx.c, _a(ctx, i)
    if a is None or i < 21:
        return None
    last = c[i]
    body = abs(last["c"] - last["o"])
    if body < 0.6 * a:
        return None
    hh = max(x["h"] for x in c[i - 20:i])
    ll = min(x["l"] for x in c[i - 20:i])
    if last["c"] > hh and _bull(last):
        return _mk(ctx, i, "LONG", last["c"] - 2 * a)
    if last["c"] < ll and _bear(last):
        return _mk(ctx, i, "SHORT", last["c"] + 2 * a)
    return None


def det_retest(ctx, i):
    c, a = ctx.c, _a(ctx, i)
    if a is None:
        return None
    last = c[i]
    for kind, side in (("H", "LONG"), ("L", "SHORT")):
        for p, lvl, _ in reversed(ctx.pivots(i, kind, 60)):
            if side == "LONG":
                if not (last["l"] <= lvl + 0.25 * a and last["c"] > lvl and _bull(last)):
                    continue
                b = next((t for t in range(p + 1, i - 1) if c[t]["c"] > lvl + 0.3 * a), None)
                if b is None or not (2 <= i - b <= 15):
                    continue
                if any(c[t]["c"] < lvl - 0.2 * a for t in range(b, i)):
                    continue
                return _mk(ctx, i, "LONG", min(last["l"], lvl) - 0.4 * a)
            else:
                if not (last["h"] >= lvl - 0.25 * a and last["c"] < lvl and _bear(last)):
                    continue
                b = next((t for t in range(p + 1, i - 1) if c[t]["c"] < lvl - 0.3 * a), None)
                if b is None or not (2 <= i - b <= 15):
                    continue
                if any(c[t]["c"] > lvl + 0.2 * a for t in range(b, i)):
                    continue
                return _mk(ctx, i, "SHORT", max(last["h"], lvl) + 0.4 * a)
    return None


def det_emax(ctx, i):
    x, a, c = X(ctx), _a(ctx, i), ctx.c
    e20, e50, e200 = x["e20"], x["e50"], x["e200"]
    if a is None or None in (e20[i], e20[i - 1], e50[i], e50[i - 1], e200[i]):
        return None
    if e20[i - 1] <= e50[i - 1] and e20[i] > e50[i] and c[i]["c"] > e200[i]:
        return _mk(ctx, i, "LONG", c[i]["c"] - 2 * a)
    if e20[i - 1] >= e50[i - 1] and e20[i] < e50[i] and c[i]["c"] < e200[i]:
        return _mk(ctx, i, "SHORT", c[i]["c"] + 2 * a)
    return None


def det_rsi2(ctx, i):
    x, a, c = X(ctx), _a(ctx, i), ctx.c
    r, e200 = x["rsi"][i], x["e200"][i]
    if a is None or r is None or e200 is None:
        return None
    last = c[i]
    if r < 30 and _bull(last) and last["c"] > e200:
        return _mk(ctx, i, "LONG", min(last["c"] - 1.2 * a, last["l"] - 0.2 * a))
    if r > 70 and _bear(last) and last["c"] < e200:
        return _mk(ctx, i, "SHORT", max(last["c"] + 1.2 * a, last["h"] + 0.2 * a))
    return None


def det_bbrev(ctx, i):
    x, a, c = X(ctx), _a(ctx, i), ctx.c
    lo, up = x["lo"], x["up"]
    if a is None or lo[i] is None or lo[i - 1] is None:
        return None
    last, prev = c[i], c[i - 1]
    if prev["c"] < lo[i - 1] and last["c"] > lo[i] and _bull(last):
        return _mk(ctx, i, "LONG", min(last["l"], prev["l"]) - 0.2 * a)
    if prev["c"] > up[i - 1] and last["c"] < up[i] and _bear(last):
        return _mk(ctx, i, "SHORT", max(last["h"], prev["h"]) + 0.2 * a)
    return None


def det_bbsq(ctx, i):
    x, a, c = X(ctx), _a(ctx, i), ctx.c
    up, lo, mid, bw = x["up"], x["lo"], x["mid"], x["bw"]
    if a is None or i < 140 or bw[i - 1] is None:
        return None
    last = c[i]
    side = "LONG" if (last["c"] > up[i] and _bull(last)) else \
           "SHORT" if (last["c"] < lo[i] and _bear(last)) else None
    if not side:
        return None
    window = [b for b in bw[i - 120:i - 1] if b is not None]
    if not window or bw[i - 1] > 1.15 * min(window):
        return None
    return _mk(ctx, i, side, mid[i])


def det_macdx(ctx, i):
    x, a, c = X(ctx), _a(ctx, i), ctx.c
    line, sig, e200 = x["line"], x["sig"], x["e200"]
    if a is None or None in (line[i], line[i - 1], sig[i], sig[i - 1], e200[i]):
        return None
    if line[i - 1] <= sig[i - 1] and line[i] > sig[i] and c[i]["c"] > e200[i]:
        return _mk(ctx, i, "LONG", c[i]["c"] - 1.5 * a)
    if line[i - 1] >= sig[i - 1] and line[i] < sig[i] and c[i]["c"] < e200[i]:
        return _mk(ctx, i, "SHORT", c[i]["c"] + 1.5 * a)
    return None


def det_st(ctx, i):
    x = X(ctx)
    d, ln = x["st_dir"], x["st_line"]
    if i < 2 or not d[i] or not d[i - 1] or ln[i] is None:
        return None
    if d[i] == 1 and d[i - 1] == -1:
        return _mk(ctx, i, "LONG", ln[i])
    if d[i] == -1 and d[i - 1] == 1:
        return _mk(ctx, i, "SHORT", ln[i])
    return None


def det_inside(ctx, i):
    c, a = ctx.c, _a(ctx, i)
    if a is None or i < 3:
        return None
    m, ib, last = c[i - 2], c[i - 1], c[i]
    if not (ib["h"] <= m["h"] and ib["l"] >= m["l"] and (m["h"] - m["l"]) >= 1.2 * a):
        return None
    if last["c"] > m["h"] and _bull(last):
        return _mk(ctx, i, "LONG", m["l"])
    if last["c"] < m["l"] and _bear(last):
        return _mk(ctx, i, "SHORT", m["h"])
    return None


def det_fib(ctx, i):
    c, a = ctx.c, _a(ctx, i)
    if a is None:
        return None
    last = c[i]
    hs, ls = ctx.pivots(i, "H", 90), ctx.pivots(i, "L", 90)
    if not hs or not ls:
        return None
    # صعودی: آخرین سقف و کف قبل از آن
    pH, vH, _ = hs[-1]
    prevL = [x for x in ls if x[0] < pH]
    if prevL and i - pH <= 40 and max(x["h"] for x in c[pH:i]) <= vH * 1.0000001:
        pL, vL, _ = prevL[-1]
        rng = vH - vL
        if rng >= 4 * a and last["l"] <= vH - 0.5 * rng and last["c"] >= vH - 0.786 * rng and _bull(last) \
                and min(x["l"] for x in c[pH:i + 1]) > vL:
            return _mk(ctx, i, "LONG", vH - 0.786 * rng - 0.3 * a)
    pL, vL, _ = ls[-1]
    prevH = [x for x in hs if x[0] < pL]
    if prevH and i - pL <= 40 and min(x["l"] for x in c[pL:i]) >= vL * 0.9999999:
        pH, vH, _ = prevH[-1]
        rng = vH - vL
        if rng >= 4 * a and last["h"] >= vL + 0.5 * rng and last["c"] <= vL + 0.786 * rng and _bear(last) \
                and max(x["h"] for x in c[pL:i + 1]) < vH:
            return _mk(ctx, i, "SHORT", vL + 0.786 * rng + 0.3 * a)
    return None


def det_engulf(ctx, i):
    x, a, c = X(ctx), _a(ctx, i), ctx.c
    e50, e200 = x["e50"][i], x["e200"][i]
    if a is None or e50 is None or e200 is None:
        return None
    last, prev = c[i], c[i - 1]
    if e50 > e200 and _bear(prev) and _bull(last) and last["o"] <= prev["c"] and last["c"] >= prev["o"] \
            and last["l"] <= e50 + 0.3 * a and last["c"] > e50:
        return _mk(ctx, i, "LONG", min(last["l"], prev["l"]) - 0.2 * a)
    if e50 < e200 and _bull(prev) and _bear(last) and last["o"] >= prev["c"] and last["c"] <= prev["o"] \
            and last["h"] >= e50 - 0.3 * a and last["c"] < e50:
        return _mk(ctx, i, "SHORT", max(last["h"], prev["h"]) + 0.2 * a)
    return None


def det_dbl(ctx, i):
    c, a = ctx.c, _a(ctx, i)
    if a is None:
        return None
    last, prev = c[i], c[i - 1]
    lows = ctx.pivots(i, "L", 80)
    if len(lows) >= 2:
        (p1, v1, _), (p2, v2, _) = lows[-2], lows[-1]
        if 10 <= p2 - p1 and abs(v1 - v2) <= 0.4 * a and i - p2 <= 25:
            neck = max(x["h"] for x in c[p1:p2 + 1])
            if prev["c"] <= neck < last["c"] and _bull(last):
                return _mk(ctx, i, "LONG", min(v1, v2) - 0.3 * a)
    highs = ctx.pivots(i, "H", 80)
    if len(highs) >= 2:
        (p1, v1, _), (p2, v2, _) = highs[-2], highs[-1]
        if 10 <= p2 - p1 and abs(v1 - v2) <= 0.4 * a and i - p2 <= 25:
            neck = min(x["l"] for x in c[p1:p2 + 1])
            if prev["c"] >= neck > last["c"] and _bear(last):
                return _mk(ctx, i, "SHORT", max(v1, v2) + 0.3 * a)
    return None


def det_vol(ctx, i):
    x, a, last = X(ctx), _a(ctx, i), ctx.c[i]
    va = x["vavg"][i]
    if a is None or not va:
        return None
    rng = last["h"] - last["l"]
    if last["v"] < 2 * va or rng <= 0 or abs(last["c"] - last["o"]) < 1.2 * a:
        return None
    if _bull(last) and (last["h"] - last["c"]) <= 0.25 * rng:
        return _mk(ctx, i, "LONG", last["c"] - 1.5 * a)
    if _bear(last) and (last["c"] - last["l"]) <= 0.25 * rng:
        return _mk(ctx, i, "SHORT", last["c"] + 1.5 * a)
    return None


def det_ichi(ctx, i):
    x, a, c = X(ctx), _a(ctx, i), ctx.c
    t, k, s52 = x["tenkan"], x["kijun"], x["s52"]
    if a is None or i < 80 or None in (t[i], t[i - 1], k[i], k[i - 1], t[i - 26], k[i - 26], s52[i - 26]):
        return None
    span_a = (t[i - 26] + k[i - 26]) / 2
    top, bot = max(span_a, s52[i - 26]), min(span_a, s52[i - 26])
    last = c[i]
    if t[i - 1] <= k[i - 1] and t[i] > k[i] and last["c"] > top:
        return _mk(ctx, i, "LONG", min(k[i], last["c"] - 1.2 * a) - 0.1 * a)
    if t[i - 1] >= k[i - 1] and t[i] < k[i] and last["c"] < bot:
        return _mk(ctx, i, "SHORT", max(k[i], last["c"] + 1.2 * a) + 0.1 * a)
    return None


DETS = {"brk": det_brk, "retest": det_retest, "emax": det_emax, "rsi2": det_rsi2, "bbrev": det_bbrev,
        "bbsq": det_bbsq, "macdx": det_macdx, "st": det_st, "inside": det_inside, "fib": det_fib,
        "engulf": det_engulf, "dbl": det_dbl, "vol": det_vol, "ichi": det_ichi}
NAMES = {"brk": "شکست دانچین ۲۰", "retest": "شکست و پولبک", "emax": "کراس EMA 20/50",
         "rsi2": "RSI برگشتی (دیپ)", "bbrev": "بولینجر برگشتی", "bbsq": "بولینجر فشردگی+شکست",
         "macdx": "کراس MACD", "st": "سوپرترند", "inside": "اینساید بار", "fib": "فیبو گلدن‌پاکت",
         "engulf": "انگالف روی EMA50", "dbl": "دوقلو (Double Top/Bottom)", "vol": "شکست با حجم",
         "ichi": "ایچیموکو"}
