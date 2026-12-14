"""اندیکاتورها با پایتون خالص (بدون numpy/pandas) تا نصب روی هاست ساده باشد."""


def ema(values: list[float], period: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    k = 2 / (period + 1)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes: list[float], period: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    avg_g, avg_l = gains / period, losses / period
    out[period] = 100 - 100 / (1 + avg_g / avg_l) if avg_l else 100.0
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_g = (avg_g * (period - 1) + max(d, 0)) / period
        avg_l = (avg_l * (period - 1) + max(-d, 0)) / period
        out[i] = 100 - 100 / (1 + avg_g / avg_l) if avg_l else 100.0
    return out


def macd(closes: list[float], fast=12, slow=26, signal=9):
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [f - s if f is not None and s is not None else None for f, s in zip(ef, es)]
    valid = [x for x in line if x is not None]
    sig_valid = ema(valid, signal)
    sig: list[float | None] = [None] * (len(line) - len(valid)) + sig_valid
    hist = [l - s if l is not None and s is not None else None for l, s in zip(line, sig)]
    return line, sig, hist


def atr(candles: list[dict], period: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(candles)
    trs = []
    for i, c in enumerate(candles):
        if i == 0:
            trs.append(c["h"] - c["l"])
        else:
            pc = candles[i - 1]["c"]
            trs.append(max(c["h"] - c["l"], abs(c["h"] - pc), abs(c["l"] - pc)))
    if len(trs) < period:
        return out
    prev = sum(trs[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(trs)):
        prev = (prev * (period - 1) + trs[i]) / period
        out[i] = prev
    return out


def swing_levels(candles: list[dict], lookback: int = 50, width: int = 3):
    """نزدیک‌ترین حمایت و مقاومت از روی سقف/کف‌های محلی."""
    seg = candles[-lookback:]
    price = candles[-1]["c"]
    highs, lows = [], []
    for i in range(width, len(seg) - width):
        h = seg[i]["h"]
        l = seg[i]["l"]
        if all(h >= seg[j]["h"] for j in range(i - width, i + width + 1)):
            highs.append(h)
        if all(l <= seg[j]["l"] for j in range(i - width, i + width + 1)):
            lows.append(l)
    res = min((h for h in highs if h > price), default=None)
    sup = max((l for l in lows if l < price), default=None)
    return sup, res


def adx_last(candles: list[dict], period: int = 14) -> float | None:
    """آخرین مقدار ADX (قدرت روند؛ زیر ~۲۰ یعنی بازار رنج)."""
    n = len(candles)
    if n < period * 2 + 2:
        return None
    tr, pdm, ndm = [], [], []
    for i in range(1, n):
        h, l, pc = candles[i]["h"], candles[i]["l"], candles[i - 1]["c"]
        up, dn = h - candles[i - 1]["h"], candles[i - 1]["l"] - l
        pdm.append(up if up > dn and up > 0 else 0.0)
        ndm.append(dn if dn > up and dn > 0 else 0.0)
        tr.append(max(h - l, abs(h - pc), abs(l - pc)))
    s_tr, s_p, s_m = sum(tr[:period]), sum(pdm[:period]), sum(ndm[:period])

    def dx() -> float:
        if s_tr == 0:
            return 0.0
        pdi, mdi = 100 * s_p / s_tr, 100 * s_m / s_tr
        return 100 * abs(pdi - mdi) / (pdi + mdi) if pdi + mdi else 0.0

    dxs = [dx()]
    for i in range(period, len(tr)):
        s_tr = s_tr - s_tr / period + tr[i]
        s_p = s_p - s_p / period + pdm[i]
        s_m = s_m - s_m / period + ndm[i]
        dxs.append(dx())
    adx = sum(dxs[:period]) / period
    for d in dxs[period:]:
        adx = (adx * (period - 1) + d) / period
    return adx
