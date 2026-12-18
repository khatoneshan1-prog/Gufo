"""محاسبه‌ی نتایج سیگنال‌ها (بدون وابستگی به دیتابیس تا تست‌پذیر باشد).

مدل R: هر سیگنال ۱R ریسک دارد (فاصله‌ی ورود تا استاپ).
پوزیشن به ۳ قسمت مساوی تقسیم می‌شود که در تارگت‌های ۱R و ۲R و ۳R بسته می‌شوند.
  استاپ قبل از هر تارگت      → -1R
  تارگت ۱ و بعد ریسک‌فری     → +0.33R
  تارگت ۱ و ۲ و بعد ریسک‌فری → +1R
  هر ۳ تارگت                 → +2R
سیگنال منقضی‌شده بدون هیچ تارگت، در آمار حساب نمی‌شود.
"""


DEFAULT_RS = (1.0, 2.0, 3.0)


def rs_from_row(r):
    """R هر تارگت از روی ردیف (ورود، استاپ، تارگت‌ها)؛ None اگر داده کافی نباشد."""
    try:
        e, sl = r["entry"], r["sl"]
        risk = abs(e - sl)
        if not risk:
            return None
        return [abs(r[k] - e) / risk for k in ("tp1", "tp2", "tp3")]
    except (KeyError, TypeError, IndexError):
        return None


def risk_pct(r) -> float:
    """درصد فاصله‌ی ورود تا استاپ (= ۱R بر حسب درصد قیمت)؛ ۰ اگر داده کافی نباشد."""
    try:
        return abs(r["entry"] - r["sl"]) / r["entry"] * 100
    except (KeyError, TypeError, ZeroDivisionError):
        return 0.0


def trade_pct(r) -> float:
    """سود/زیان این سیگنال بر حسب درصد حرکت قیمت (بدون اهرم)."""
    return realized_r(r["status"], r["hit_tp"], rs_from_row(r)) * risk_pct(r)


def realized_r(status: str, hit: int, rs=None) -> float:
    """rs: R هر تارگت (پیش‌فرض ۱،۲،۳). هر تارگت یک‌سوم پوزیشن را می‌بندد."""
    rs = rs or DEFAULT_RS
    if hit >= 1:
        return sum(rs[:hit]) / 3
    if status == "sl":
        return -1.0
    return 0.0


def counted(status: str, hit: int) -> bool:
    return not (status == "expired" and hit == 0)


def summarize(rows) -> dict:
    out = {"total": 0, "win": 0, "loss": 0, "tp3": 0, "r": 0.0, "pct": 0.0}
    for r in rows:
        st, hit = r["status"], r["hit_tp"]
        if not counted(st, hit):
            continue
        out["total"] += 1
        out["r"] += realized_r(st, hit, rs_from_row(r))
        out["pct"] += trade_pct(r)
        if hit >= 1:
            out["win"] += 1
        else:
            out["loss"] += 1
        if hit >= 3:
            out["tp3"] += 1
    return out


def group(rows, key) -> dict:
    buckets: dict = {}
    for r in rows:
        buckets.setdefault(key(r), []).append(r)
    return {k: summarize(v) for k, v in buckets.items()}


def merge(summaries) -> dict:
    out = {"total": 0, "win": 0, "loss": 0, "tp3": 0, "r": 0.0, "pct": 0.0}
    for s in summaries:
        for k in out:
            out[k] += s.get(k, 0)
    return out


def winrate(s: dict) -> int:
    return round(s["win"] / s["total"] * 100) if s["total"] else 0


def result_label(status: str, hit: int) -> tuple[str, str]:
    from i18n import tr
    if status == "tp3":
        return "🏆", tr("هر ۳ تارگت", "All 3 targets")
    if status == "sl":
        return "🛑", tr("حد ضرر", "Stop loss")
    if status == "be":
        return "✅", tr(f"تارگت {hit} و ریسک‌فری", f"Target {hit}, risk-free")
    if hit:
        return "✅", tr(f"تارگت {hit} و منقضی", f"Target {hit}, expired")
    return "⏳", tr("منقضی", "Expired")
