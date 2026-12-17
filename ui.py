"""اجزای ظاهری مشترک پیام‌ها (استایل کانال‌های حرفه‌ای تلگرام).

نکته‌ی فارسی/انگلیسی: در متن راست‌به‌چپ، علامت منفی و درصد و حرف R اگر بدون محافظ بیایند جابه‌جا
نمایش داده می‌شوند (مثلاً «1.0-» به‌جای «-1.0»). برای همین هر قطعه‌ی عددی با LRM و هر خط با RLM
شروع/محافظت می‌شود.
"""
from i18n import is_en

LRM = "‎"      # شروع/پایان قطعه‌ی چپ‌به‌راست (عدد، نماد)
RLM = "‏"      # شروع خط راست‌به‌چپ
SEP = "━━━━━━━━━━━━━━━"


def _rlm() -> str:
    return "" if is_en() else RLM


def ltr(text) -> str:
    return f"{LRM}{text}{LRM}"


def r_str(r: float) -> str:
    return ltr(f"{r:+.1f}R")


def pct_str(p: float, signed: bool = False) -> str:
    return ltr(f"{p:+.1f}%" if signed else f"{p:.0f}%")


def fmt(x: float) -> str:
    if x >= 1000:
        return f"{x:,.2f}"
    if x >= 10:
        return f"{x:.4f}".rstrip("0").rstrip(".")
    if x >= 1:
        return f"{x:.5f}".rstrip("0").rstrip(".")
    return f"{x:.8f}".rstrip("0").rstrip(".")


def price(x: float) -> str:
    """قیمت داخل code (قابل کپی با یک لمس)؛ LRM بیرون از code تا موقع کپی همراهش نیاید."""
    return f"{LRM}<code>{fmt(x)}</code>"


def bar(score: float, n: int = 10) -> str:
    filled = max(0, min(n, round(score / 100 * n)))
    return "▰" * filled + "▱" * (n - filled)


def rtl(text: str) -> str:
    """هر خط را با RLM شروع می‌کند تا حتی خط‌هایی که با نماد انگلیسی شروع می‌شوند راست‌چین بمانند."""
    return "\n".join((_rlm() + line) if line.strip() else line for line in text.split("\n"))


def card(lines: list[str]) -> str:
    """بلوک نقل‌قول (blockquote) با خط کناری؛ برای جدا کردن اطلاعات اصلی."""
    return "<blockquote>" + rtl("\n".join(lines)) + "</blockquote>"


def head(emoji: str, title: str, sub: str | None = None) -> str:
    out = f"{_rlm()}{emoji} <b>{title}</b>"
    if sub:
        out += f"\n{_rlm()}{sub}"
    return out + f"\n{SEP}"


def page(*blocks: str) -> str:
    """بلوک‌ها را با یک خط خالی از هم جدا می‌کند و RTL می‌کند."""
    return rtl("\n\n".join(b for b in blocks if b))
