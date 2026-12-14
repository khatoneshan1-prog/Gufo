"""ماشین‌حساب ریسک و حجم پوزیشن (محاسبه‌ی خالص، بدون وابستگی به ربات)."""
import math

FEE = 0.0006                  # کارمزد تقریبی هر طرف (فیوچرز)
LIQ_BUFFER = 0.8              # استاپ باید قبل از ۸۰٪ فاصله‌ی لیکویید بخورد


def position(balance: float, risk_pct: float, entry: float, stop: float, fee: float = FEE) -> dict:
    if balance <= 0 or entry <= 0 or stop <= 0:
        raise ValueError("مقدارها باید مثبت باشن")
    if not 0 < risk_pct <= 100:
        raise ValueError("درصد ریسک باید بین ۰ و ۱۰۰ باشه")
    if entry == stop:
        raise ValueError("قیمت ورود و استاپ نباید برابر باشن")
    long_ = stop < entry
    dist = abs(entry - stop)
    stop_pct = dist / entry * 100
    risk_amt = balance * risk_pct / 100
    qty = risk_amt / dist
    notional = qty * entry
    lev_needed = notional / balance
    lev_safe = max(1, min(125, int(100 * LIQ_BUFFER / stop_pct)))
    sign = 1 if long_ else -1
    return {
        "side": "LONG" if long_ else "SHORT", "stop_pct": stop_pct, "risk_amt": risk_amt,
        "qty": qty, "notional": notional, "lev_needed": lev_needed, "lev_safe": lev_safe,
        "margin": notional / max(1, math.ceil(lev_needed)), "fees": notional * fee * 2,
        "targets": [(k, entry + sign * dist * k, risk_amt * k) for k in (1, 2, 3)],
        "fits": lev_needed <= lev_safe,
    }
