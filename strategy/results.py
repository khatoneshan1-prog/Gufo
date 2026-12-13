"""محاسبه‌ی نتایج سیگنال‌ها (بدون وابستگی به دیتابیس تا تست‌پذیر باشد).

مدل R: هر سیگنال ۱R ریسک دارد (فاصله‌ی ورود تا استاپ).
پوزیشن به ۳ قسمت مساوی تقسیم می‌شود که در تارگت‌های ۱R و ۲R و ۳R بسته می‌شوند.
  استاپ قبل از هر تارگت      → -1R
  تارگت ۱ و بعد ریسک‌فری     → +0.33R
  تارگت ۱ و ۲ و بعد ریسک‌فری → +1R
  هر ۳ تارگت                 → +2R
سیگنال منقضی‌شده بدون هیچ تارگت، در آمار حساب نمی‌شود.
"""


def realized_r(status: str, hit: int) -> float:
    if hit >= 1:
        return sum(range(1, hit + 1)) / 3
    if status == "sl":
        return -1.0
    return 0.0


def counted(status: str, hit: int) -> bool:
    return not (status == "expired" and hit == 0)


def summarize(rows) -> dict:
    out = {"total": 0, "win": 0, "loss": 0, "tp3": 0, "r": 0.0}
    for r in rows:
        st, hit = r["status"], r["hit_tp"]
        if not counted(st, hit):
            continue
        out["total"] += 1
        out["r"] += realized_r(st, hit)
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
    out = {"total": 0, "win": 0, "loss": 0, "tp3": 0, "r": 0.0}
    for s in summaries:
        for k in out:
            out[k] += s[k]
    return out


def winrate(s: dict) -> int:
    return round(s["win"] / s["total"] * 100) if s["total"] else 0


def result_label(status: str, hit: int) -> tuple[str, str]:
    if status == "tp3":
        return "🏆", "هر ۳ تارگت"
    if status == "sl":
        return "🛑", "حد ضرر"
    if status == "be":
        return "✅", f"تارگت {hit} و ریسک‌فری"
    if hit:
        return "✅", f"تارگت {hit} و منقضی"
    return "⏳", "منقضی"
