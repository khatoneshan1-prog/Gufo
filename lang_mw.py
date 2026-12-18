"""میدل‌ویر: زبان کاربر را قبل از هر هندلر در ContextVar می‌گذارد."""
import db
import i18n

_CACHE: dict[int, str] = {}


async def get(uid: int) -> str | None:
    if uid in _CACHE:
        return _CACHE[uid]
    try:
        lang = await db.get_lang(uid)
    except Exception:  # noqa: BLE001
        lang = None
    if lang:
        _CACHE[uid] = lang
    return lang


async def set_(uid: int, lang: str):
    await db.set_lang(uid, lang)
    _CACHE[uid] = lang


async def middleware(handler, event, data):
    u = getattr(event, "from_user", None)
    i18n.use((await get(u.id)) if u else None)
    data["lang_known"] = bool(u and _CACHE.get(u.id))
    return await handler(event, data)


# ---------- صرافی انتخابی کاربر ----------
_EX: dict[int, str] = {}


async def get_exch(uid: int) -> str:
    """صرافی انتخابی کاربر (پیش‌فرض توبیت)."""
    import config
    if uid in _EX:
        return _EX[uid]
    try:
        ex = await db.get_exch(uid)
    except Exception:  # noqa: BLE001
        ex = None
    if ex in config.EXCHANGES:
        _EX[uid] = ex
        return ex
    return config.DEFAULT_EXCH


async def has_exch(uid: int) -> bool:
    import config
    return (await db.get_exch(uid)) in config.EXCHANGES


async def set_exch(uid: int, ex: str):
    await db.set_exch(uid, ex)
    _EX[uid] = ex
