"""آزمایشگاه استراتژی: چند روش مرسوم پرایس‌اکشن/اسمارت‌مانی با قوانین دقیق و قابل‌بک‌تست.

هر آشکارساز det(ctx, i) فقط از کندل‌های ≤ i استفاده می‌کند (بدون نگاه به آینده) و یا None یا
یک سیگنال (ورود = کلوز کندل i، استاپ ساختاری، تارگت ۱R/۲R/۳R) برمی‌گرداند:

  sr    حمایت/مقاومت: لمس ناحیه‌ای با ≥۲ برخورد قبلی + کندل برگشتی (پین‌بار/انگالف)
  ob    اوردر بلاک: آخرین کندل مخالف قبل از حرکت انفجاری که ساختار را شکسته؛ ورود در اولین بازگشت
  tl    ترند لاین: خط گذرنده از دو کف (سقف) قبلی؛ ورود روی برخورد مجدد خط
  ict   ICT: جمع‌کردن نقدینگی (sweep) زیر کف/بالای سقف + شکست ساختار (MSS) + وجود FVG
  rtm   RTM/عرضه‌وتقاضا: بیس کوچک + خروج انفجاری؛ ورود در اولین بازگشت به بیس (Fresh)
  mix   اولین سیگنال از میان همه‌ی بالا
  rand  خط پایه: ورود تصادفی با همان هندسه‌ی استاپ/تارگت (برای دیدن اینکه شانس چقدر می‌دهد)

هدف این ماژول «ادعا» نیست؛ فقط اندازه‌گیری است که کدام قانون، بعد از کارمزد، لبه‌ای نسبت به
ورود تصادفی دارد.
"""
import random
from bisect import bisect_left, bisect_right

from .indicators import atr
from .signals import _build

W = 3                   # پهنای پیوت (کندل‌های دو طرف)
SCORE = 75              # امتیاز ظاهری (فقط برای قالب سیگنال)


class Ctx:
    """محاسبات یک‌بارِ یک ارز (علّی: هر مقدار فقط به کندل‌های قبلی بستگی دارد)."""

    def __init__(self, candles: list[dict], seed: int = 0):
        self.c = candles
        self.n = len(candles)
        self.atr = atr(candles)
        self.seed = seed
        piv = []
        for p in range(W, self.n - W):
            h, l = candles[p]["h"], candles[p]["l"]
            if all(h > candles[p - k]["h"] and h >= candles[p + k]["h"] for k in range(1, W + 1)):
                piv.append((p, h, "H"))
            if all(l < candles[p - k]["l"] and l <= candles[p + k]["l"] for k in range(1, W + 1)):
                piv.append((p, l, "L"))
        piv.sort(key=lambda x: x[0])
        self.piv = piv
        self.ps = [x[0] for x in piv]
        self.conf = [x[0] + W for x in piv]           # پیوت فقط بعد از W کندل تأیید می‌شود
        self._zones: dict[str, dict[int, list]] = {}

    def pivots(self, i: int, kind: str, lookback: int):
        lo = bisect_left(self.ps, i - lookback)
        hi = bisect_right(self.conf, i)
        return [x for x in self.piv[lo:hi] if x[2] == kind]


def _mk(ctx: Ctx, i: int, side: str, sl: float):
    c, a = ctx.c[i]["c"], ctx.atr[i]
    risk = (c - sl) if side == "LONG" else (sl - c)
    if a is None or risk < 0.8 * a or risk > 3.5 * a:
        return None
    return _build(side, c, sl, risk, SCORE, "futures")


def _bull(c): return c["c"] > c["o"]
def _bear(c): return c["c"] < c["o"]


def _rejection(c, side: str) -> bool:
    """کندل برگشتی: سایه‌ی بلند در جهت مخالف + بسته‌شدن در جهت سیگنال."""
    rng = c["h"] - c["l"]
    if rng <= 0:
        return False
    if side == "LONG":
        return _bull(c) and (min(c["o"], c["c"]) - c["l"]) >= 0.4 * rng
    return _bear(c) and (c["h"] - max(c["o"], c["c"])) >= 0.4 * rng


# ---------------- ۱) حمایت و مقاومت ----------------
def det_sr(ctx: Ctx, i: int):
    a, last = ctx.atr[i], ctx.c[i]
    if a is None:
        return None
    for kind, side in (("L", "LONG"), ("H", "SHORT")):
        pv = ctx.pivots(i, kind, 150)
        for p, lvl, _ in reversed(pv):
            if i - p < 6:
                continue
            touches = sum(1 for q, v, _ in pv if abs(v - lvl) <= 0.5 * a)
            if touches < 2:
                continue
            if side == "LONG":
                near = lvl - 0.8 * a <= last["l"] <= lvl + 0.15 * a and last["c"] > lvl
            else:
                near = lvl - 0.15 * a <= last["h"] <= lvl + 0.8 * a and last["c"] < lvl
            if near and _rejection(last, side):
                sl = (min(last["l"], lvl) - 0.3 * a) if side == "LONG" else (max(last["h"], lvl) + 0.3 * a)
                return _mk(ctx, i, side, sl)
    return None


# ---------------- ناحیه‌های اوردر بلاک و RTM (از قبل محاسبه می‌شوند) ----------------
def _first_touch_zones(ctx: Ctx, raw: list[tuple], expire: int = 80) -> dict[int, list]:
    """raw: (side, zl, zh, formed). اولین کندلِ بعد از تشکیل که وارد ناحیه شود = رویداد بازگشت."""
    ev: dict[int, list] = {}
    c = ctx.c
    for side, zl, zh, formed in raw:
        for t in range(formed + 1, min(ctx.n, formed + 1 + expire)):
            hit = c[t]["l"] <= zh if side == "LONG" else c[t]["h"] >= zl
            if hit:
                ev.setdefault(t, []).append((side, zl, zh))
                break
    return ev


def _ob_raw(ctx: Ctx):
    c, raw = ctx.c, []
    for j in range(20, ctx.n - 4):
        a = ctx.atr[j]
        if a is None:
            continue
        rng_hi = max(x["h"] for x in c[j - 15:j])
        rng_lo = min(x["l"] for x in c[j - 15:j])
        if _bear(c[j]) and _bull(c[j + 1]):
            for k in range(1, 4):
                if c[j + k]["c"] > rng_hi and c[j + k]["c"] - c[j]["h"] >= 1.5 * a:
                    raw.append(("LONG", c[j]["l"], c[j]["h"], j + k))
                    break
        if _bull(c[j]) and _bear(c[j + 1]):
            for k in range(1, 4):
                if c[j + k]["c"] < rng_lo and c[j]["l"] - c[j + k]["c"] >= 1.5 * a:
                    raw.append(("SHORT", c[j]["l"], c[j]["h"], j + k))
                    break
    return raw


def _rtm_raw(ctx: Ctx):
    c, raw = ctx.c, []
    for j in range(20, ctx.n - 2):
        a = ctx.atr[j]
        if a is None:
            continue
        # بیس: ۱ تا ۳ کندل کوچک و فشرده که آخرینش j است
        base = []
        for b in range(j, max(j - 3, 0), -1):
            if c[b]["h"] - c[b]["l"] <= 0.9 * a:
                base.append(b)
            else:
                break
        if not base:
            continue
        zl = min(c[b]["l"] for b in base)
        zh = max(c[b]["h"] for b in base)
        if zh - zl > 1.2 * a:
            continue
        d = c[j + 1]
        body, rng = abs(d["c"] - d["o"]), d["h"] - d["l"]
        if rng <= 0 or body < 1.2 * a or body < 0.6 * rng:
            continue
        if _bull(d) and d["c"] > zh:
            raw.append(("LONG", zl, zh, j + 1))
        elif _bear(d) and d["c"] < zl:
            raw.append(("SHORT", zl, zh, j + 1))
    return raw


def _zone_det(name: str, raw_fn):
    def det(ctx: Ctx, i: int):
        if name not in ctx._zones:
            ctx._zones[name] = _first_touch_zones(ctx, raw_fn(ctx))
        a, last = ctx.atr[i], ctx.c[i]
        if a is None:
            return None
        for side, zl, zh in ctx._zones[name].get(i, []):
            if side == "LONG" and last["c"] > zl and _bull(last):
                return _mk(ctx, i, "LONG", min(zl, last["l"]) - 0.2 * a)
            if side == "SHORT" and last["c"] < zh and _bear(last):
                return _mk(ctx, i, "SHORT", max(zh, last["h"]) + 0.2 * a)
        return None
    return det


det_ob = _zone_det("ob", _ob_raw)
det_rtm = _zone_det("rtm", _rtm_raw)


# ---------------- ۳) ترند لاین ----------------
def det_tl(ctx: Ctx, i: int):
    a, c = ctx.atr[i], ctx.c
    last = c[i]
    if a is None:
        return None
    for kind, side in (("L", "LONG"), ("H", "SHORT")):
        pv = ctx.pivots(i, kind, 100)
        if len(pv) < 2:
            continue
        (p1, v1, _), (p2, v2, _) = pv[-2], pv[-1]
        if p2 - p1 < 8 or i - p2 < 3:
            continue
        if side == "LONG" and v2 <= v1:
            continue
        if side == "SHORT" and v2 >= v1:
            continue
        line = v2 + (v2 - v1) / (p2 - p1) * (i - p2)
        if side == "LONG":
            touch = line - 0.5 * a <= last["l"] <= line + 0.2 * a and last["c"] > line
        else:
            touch = line - 0.2 * a <= last["h"] <= line + 0.5 * a and last["c"] < line
        if not (touch and _rejection(last, side)):
            continue
        slope = (v2 - v1) / (p2 - p1)
        # خط باید دست‌نخورده مانده باشد: هیچ کلوزی بین p1 و i-1 آن را نشکسته باشد
        ok = True
        for t in range(p1, i):
            lv = v1 + slope * (t - p1)
            if (side == "LONG" and c[t]["c"] < lv - 0.1 * a) or (side == "SHORT" and c[t]["c"] > lv + 0.1 * a):
                ok = False
                break
        if ok:
            sl = (min(last["l"], line) - 0.3 * a) if side == "LONG" else (max(last["h"], line) + 0.3 * a)
            return _mk(ctx, i, side, sl)
    return None


# ---------------- ۴) ICT: sweep + MSS + FVG ----------------
def _has_fvg(c, lo: int, hi: int, side: str) -> bool:
    for m in range(max(lo, 1), hi):
        if m + 1 > hi:
            break
        if side == "LONG" and c[m - 1]["h"] < c[m + 1]["l"]:
            return True
        if side == "SHORT" and c[m - 1]["l"] > c[m + 1]["h"]:
            return True
    return False


def det_ict(ctx: Ctx, i: int):
    a, c = ctx.atr[i], ctx.c
    last = c[i]
    if a is None:
        return None
    body = abs(last["c"] - last["o"])
    if body < 0.9 * a:
        return None                                     # MSS باید با کندل انرژی‌دار باشد
    for kind, side in (("L", "LONG"), ("H", "SHORT")):
        if (side == "LONG") != _bull(last):
            continue
        for k in range(1, 7):
            s = i - k
            pv = ctx.pivots(s - 1, kind, 40)
            if not pv:
                continue
            lvl = min(v for _, v, _ in pv) if side == "LONG" else max(v for _, v, _ in pv)
            sweep = (c[s]["l"] < lvl and c[s]["c"] > lvl) if side == "LONG" else \
                    (c[s]["h"] > lvl and c[s]["c"] < lvl)
            if not sweep:
                continue
            between = c[s + 1:i]
            if side == "LONG":
                struct = max([x["h"] for x in between] + [c[s]["h"]])
                if last["c"] > struct and _has_fvg(c, s, i, "LONG"):
                    return _mk(ctx, i, "LONG", min(x["l"] for x in c[s:i + 1]) - 0.1 * a)
            else:
                struct = min([x["l"] for x in between] + [c[s]["l"]])
                if last["c"] < struct and _has_fvg(c, s, i, "SHORT"):
                    return _mk(ctx, i, "SHORT", max(x["h"] for x in c[s:i + 1]) + 0.1 * a)
    return None


# ---------------- خط پایه: ورود تصادفی ----------------
def det_rand(ctx: Ctx, i: int):
    rnd = random.Random(ctx.seed * 1_000_003 + i)
    if rnd.random() > 0.04:
        return None
    a = ctx.atr[i]
    if a is None:
        return None
    side = "LONG" if rnd.random() < 0.5 else "SHORT"
    c = ctx.c[i]["c"]
    return _mk(ctx, i, side, c - 1.5 * a if side == "LONG" else c + 1.5 * a)


def det_mix(ctx: Ctx, i: int):
    for d in (det_ict, det_ob, det_rtm, det_tl, det_sr):
        s = d(ctx, i)
        if s:
            return s
    return None


LAB = {"sr": det_sr, "ob": det_ob, "tl": det_tl, "ict": det_ict, "rtm": det_rtm,
       "mix": det_mix, "rand": det_rand}
NAMES_FA = {"sr": "حمایت/مقاومت", "ob": "اوردر بلاک", "tl": "ترند لاین", "ict": "ICT (سوییپ+MSS)",
            "rtm": "RTM / عرضه‌وتقاضا", "mix": "ترکیبی", "rand": "تصادفی (خط پایه)"}


from . import lab2  # noqa: E402  (ثبت استراتژی‌های بیشتر)
LAB.update(lab2.DETS)
NAMES_FA.update(lab2.NAMES)

from . import lab3  # noqa: E402
LAB.update(lab3.DETS)
NAMES_FA.update(lab3.NAMES)
