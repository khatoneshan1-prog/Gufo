"""تارگت‌های ساختاری: به‌جای ۱R/۲R/۳R ثابت، تارگت‌ها روی حمایت/مقاومت‌های واقعی (پیوت‌ها) می‌نشینند.

قانون ثابت (برای قابل‌بک‌تست بودن):
  • سطوح = پیوت‌های تأییدشده‌ی ۳۰۰ کندل اخیر در جهت معامله (برای لانگ سقف‌ها، برای شورت کف‌ها)
  • فقط سطوحی که بین ۰.۸R تا ۵R از ورود فاصله دارند؛ سطوح نزدیک‌تر از ۰.۳R به هم یکی حساب می‌شن
  • تارگت‌ها ۱، ۲، ۳ = سه سطح اول؛ کمی (۰.۰۵ ATR) قبل از سطح تا لمس نشده‌ی قیمت جا نماند
  • اگر سه سطح پیدا نشد، باقی تارگت‌ها با ضرایب ثابت (حداقل ۱R بعد از قبلی) پر می‌شن
R هر تارگت در سیگنال ذخیره می‌شود (sig["rs"]) تا آمار با فاصله‌ی واقعی حساب شود.
"""


def structural_targets(ctx, i: int, sig: dict, min_r: float = 0.8, max_r: float = 5.0,
                       merge_r: float = 0.3) -> dict:
    entry, sl = sig["entry"], sig["sl"]
    risk = abs(entry - sl)
    long_ = sig["side"] == "LONG"
    a = ctx.atr[i] or 0.0
    buf = 0.05 * a
    levels = []
    for _, v, _ in ctx.pivots(i, "H" if long_ else "L", 300):
        d = ((v - entry) if long_ else (entry - v)) / risk - buf / risk
        if min_r <= d <= max_r:
            levels.append(d)
    levels.sort()
    rs: list[float] = []
    for d in levels:
        if not rs or d - rs[-1] >= merge_r:
            rs.append(d)
        if len(rs) == 3:
            break
    while len(rs) < 3:
        k = len(rs) + 1
        rs.append(max(float(k), rs[-1] + 1.0) if rs else 1.0)
    sign = 1 if long_ else -1
    out = dict(sig)
    out["rs"] = rs
    out["tps"] = [entry + sign * risk * r for r in rs]
    return out
