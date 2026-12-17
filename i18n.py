"""دوزبانه (fa/en): زبان هر درخواست در یک ContextVar نگه داشته می‌شود تا توابع قالب‌بندی
بدون پارامتر اضافه بتوانند متن درست را انتخاب کنند."""
from contextvars import ContextVar

LANGS = ("fa", "en")
_lang: ContextVar[str] = ContextVar("lang", default="fa")


class Bi(str):
    """رشته‌ی فارسی که ترجمه‌ی انگلیسی‌اش را هم همراه دارد (برای دلیل‌های تحلیل و ...)."""
    en: str

    def __new__(cls, fa: str, en: str):
        o = super().__new__(cls, fa)
        o.en = en
        return o


def use(lang: str | None):
    _lang.set(lang if lang in LANGS else "fa")


def cur() -> str:
    return _lang.get()


def is_en() -> bool:
    return _lang.get() == "en"


def tr(fa, en=None) -> str:
    """انتخاب متن بر اساس زبان فعلی. اگر fa از نوع Bi باشد en از خودش خوانده می‌شود."""
    if en is None:
        en = getattr(fa, "en", fa)
    return en if is_en() else str(fa)


class with_lang:
    """with with_lang('en'): ..."""
    def __init__(self, lang):
        self.lang = lang

    def __enter__(self):
        self.tok = _lang.set(self.lang if self.lang in LANGS else "fa")

    def __exit__(self, *a):
        _lang.reset(self.tok)
