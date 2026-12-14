"""الگوهای کلاسیک: تئوری داو، سر و شانه، مثلث، گوه، پرچم. همه علّی (فقط کندل‌های ≤ i)."""
from .lab import Ctx, _bear, _bull, _mk


def det_dow(ctx: Ctx, i: int):
    """تئوری داو: ساختار HH/HL = روند صعودی؛ ورود روی شکست آخرین سقف (ادامه‌ی روند)، استاپ زیر آخرین کف."""
    a, c = ctx.atr[i], ctx.c
    if a is None:
        return None
    hs, ls = ctx.pivots(i, "H", 80), ctx.pivots(i, "L", 80)
    if len(hs) < 2 or len(ls) < 2:
        return None
    last, prev = c[i], c[i - 1]
    (_, h1, _), (ph, h2, _) = hs[-2], hs[-1]
    (_, l1, _), (pl, l2, _) = ls[-2], ls[-1]
    if h2 > h1 and l2 > l1 and i - ph <= 40 and prev["c"] <= h2 < last["c"] and _bull(last):
        return _mk(ctx, i, "LONG", l2 - 0.2 * a)
    if h2 < h1 and l2 < l1 and i - pl <= 40 and prev["c"] >= l2 > last["c"] and _bear(last):
        return _mk(ctx, i, "SHORT", h2 + 0.2 * a)
    return None


def det_hs(ctx: Ctx, i: int):
    """سر و شانه (و معکوسش): خط گردن افقی، ورود روی شکست، استاپ بالای/پایین شانه‌ی راست."""
    a, c = ctx.atr[i], ctx.c
    if a is None:
        return None
    last, prev = c[i], c[i - 1]
    hs = ctx.pivots(i, "H", 120)
    if len(hs) >= 3:
        (p1, v1, _), (p2, v2, _), (p3, v3, _) = hs[-3:]
        if v2 - max(v1, v3) >= a and abs(v1 - v3) <= 0.35 * (v2 - min(v1, v3)) and i - p3 <= 30:
            neck = min(x["l"] for x in c[p1:p3 + 1])
            if prev["c"] >= neck > last["c"] and _bear(last):
                return _mk(ctx, i, "SHORT", v3 + 0.3 * a)
    ls = ctx.pivots(i, "L", 120)
    if len(ls) >= 3:
        (p1, v1, _), (p2, v2, _), (p3, v3, _) = ls[-3:]
        if min(v1, v3) - v2 >= a and abs(v1 - v3) <= 0.35 * (max(v1, v3) - v2) and i - p3 <= 30:
            neck = max(x["h"] for x in c[p1:p3 + 1])
            if prev["c"] <= neck < last["c"] and _bull(last):
                return _mk(ctx, i, "LONG", v3 - 0.3 * a)
    return None


def _lines(ctx: Ctx, i: int):
    hs, ls = ctx.pivots(i, "H", 80), ctx.pivots(i, "L", 80)
    if len(hs) < 2 or len(ls) < 2:
        return None
    (p1, v1, _), (p2, v2, _) = hs[-2], hs[-1]
    (q1, w1, _), (q2, w2, _) = ls[-2], ls[-1]
    if p2 - p1 < 6 or q2 - q1 < 6 or i - max(p2, q2) > 25:
        return None
    sh, sl = (v2 - v1) / (p2 - p1), (w2 - w1) / (q2 - q1)
    up, lo = v2 + sh * (i - p2), w2 + sl * (i - q2)
    if up <= lo:
        return None
    return sh, sl, up, lo


def _breaks(ctx: Ctx, i: int, up_now: float, lo_now: float, sh: float, sl: float):
    """کلوز قبلی داخل خطوط و کلوز فعلی بیرون آن‌ها؛ 'up' / 'down' / None."""
    a, last, prev = ctx.atr[i], ctx.c[i], ctx.c[i - 1]
    up_prev, lo_prev = up_now - sh, lo_now - sl
    if lo_prev <= prev["c"] <= up_prev:
        if last["c"] > up_now + 0.1 * a and _bull(last):
            return "up"
        if last["c"] < lo_now - 0.1 * a and _bear(last):
            return "down"
    return None


def det_tri(ctx: Ctx, i: int):
    """مثلث متقارن: خط بالا رو به پایین و خط پایین رو به بالا؛ شکست هر طرف."""
    a = ctx.atr[i]
    r = _lines(ctx, i)
    if a is None or not r:
        return None
    sh, sl, up, lo = r
    if not (sh < 0 < sl) or up - lo < 0.8 * a:
        return None
    b = _breaks(ctx, i, up, lo, sh, sl)
    mid = (up + lo) / 2
    return _mk(ctx, i, "LONG", mid) if b == "up" else _mk(ctx, i, "SHORT", mid) if b == "down" else None


def det_wedge(ctx: Ctx, i: int):
    """گوه: صعودی (هر دو خط بالا، همگرا) = شورت روی شکست پایین؛ نزولی = لانگ روی شکست بالا."""
    a = ctx.atr[i]
    r = _lines(ctx, i)
    if a is None or not r:
        return None
    sh, sl, up, lo = r
    if not (sh < sl) or up - lo < 0.8 * a:
        return None
    b = _breaks(ctx, i, up, lo, sh, sl)
    mid = (up + lo) / 2
    if sh > 0 and sl > 0 and b == "down":
        return _mk(ctx, i, "SHORT", mid)
    if sh < 0 and sl < 0 and b == "up":
        return _mk(ctx, i, "LONG", mid)
    return None


def det_flag(ctx: Ctx, i: int):
    """پرچم: حرکت قوی (میله) + تثبیت فشرده ۵ تا ۱۵ کندل + شکست هم‌جهت میله."""
    a, c = ctx.atr[i], ctx.c
    if a is None or i < 30:
        return None
    last = c[i]
    if _bull(last) and last["c"] > max(x["h"] for x in c[i - 5:i]):
        side = "LONG"
    elif _bear(last) and last["c"] < min(x["l"] for x in c[i - 5:i]):
        side = "SHORT"
    else:
        return None
    for L in range(5, 16):
        hi, lo = max(x["h"] for x in c[i - L:i]), min(x["l"] for x in c[i - L:i])
        if side == "LONG" and last["c"] > hi:
            pole = c[i - L]["c"] - min(x["l"] for x in c[i - L - 8:i - L])
            if pole >= 3 * a and hi - lo <= 0.5 * pole:
                return _mk(ctx, i, "LONG", lo - 0.1 * a)
        if side == "SHORT" and last["c"] < lo:
            pole = max(x["h"] for x in c[i - L - 8:i - L]) - c[i - L]["c"]
            if pole >= 3 * a and hi - lo <= 0.5 * pole:
                return _mk(ctx, i, "SHORT", hi + 0.1 * a)
    return None


DETS = {"dow": det_dow, "hs": det_hs, "tri": det_tri, "wedge": det_wedge, "flag": det_flag}
NAMES = {"dow": "تئوری داو (HH/HL)", "hs": "سر و شانه", "tri": "مثلث متقارن",
         "wedge": "گوه (Wedge)", "flag": "پرچم (Flag)"}
