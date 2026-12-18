"""اسکنر خودکار (شکار جغد): پیدا کردن سیگنال جدید و پیگیری تارگت/استاپ سیگنال‌های باز.

سیگنال‌ها دو منشأ دارند (ستون src):
  scan    اسکنر ساخته؛ اگر broadcast=True برای همه‌ی VIPها (و کانال) فرستاده شده، وگرنه «آزمایشی» (paper)
  manual  از تحلیل دستی یک کاربر ساخته شده؛ فقط به کسانی که دیده‌اند خبر می‌رسد
کاربر رایگانی که سیگنالی را (با ورود قفل‌شده) دیده، بعداً از نتیجه‌اش باخبر می‌شود: چه برد، چه باخت.

حفاظت‌ها (بعد از دوره‌ی استاپ‌های پشت‌سرهم):
  • توقف روی یک ارز بعد از خوردن استاپ (COOLDOWN_H ساعت؛ بعد از دو استاپ پشت‌سرهم دو برابر)
  • سقف سیگنال باز هم‌جهت (MAX_SAME_DIR) چون ارزهای کریپتو همبسته‌اند
  • قطع‌کن: اگر مجموع R چند سیگنال بسته‌ی اخیر خیلی بد بود، ارسال به VIPها قطع می‌شود و
    سیگنال‌ها فقط به‌صورت آزمایشی ثبت می‌شوند تا نتایج دوباره خوب شود
"""
import asyncio
import logging
from datetime import timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError

import config
import db
import keyboards as K
import i18n
from data import market
from data.context import get_context
from strategy.lab import Ctx, det_tl
from strategy.lab2 import det_brk
from strategy.lab3 import det_flag
from strategy.results import realized_r, rs_from_row
from strategy.targets import structural_targets
from strategy.signals import (MARKET_FA, disclaimer, analyze, event_text, format_signal_block,
                              sig_from_row, stat_line, sym_name)
from ui import head, page

log = logging.getLogger("scanner")
SIGNAL_TTL = timedelta(days=7)        # سیگنال بعد از ۷ روز بدون نتیجه منقضی می‌شود
FOREX_EVERY = 4                       # فارکس هر ۴ دور اسکن (محدودیت API رایگان)

STATE = {"last_scan": None, "paper": None, "paper_reason": "", "gates": {}}


async def _send(bot: Bot, uid, text: str, markup=None) -> bool:
    try:
        await bot.send_message(uid, text, reply_markup=markup)
        return True
    except TelegramForbiddenError:
        if isinstance(uid, int):
            await db.mark_blocked(uid)
    except Exception as e:  # noqa: BLE001
        log.warning("send to %s failed: %s", uid, e)
    return False


def _render(build, lang: str, cache: dict) -> str:
    """build: متن آماده یا تابعی که در زبان فعلی متن می‌سازد؛ برای هر زبان یک بار ساخته می‌شود."""
    if not callable(build):
        return build
    if lang not in cache:
        with i18n.with_lang(lang):
            cache[lang] = build()
    return cache[lang]


async def _send_vips(bot: Bot, build, exch: str | None = None) -> set[int]:
    """برای همه‌ی VIPها (و ادمین‌ها) به زبان خودشان و کانال؛ مجموعه‌ی دریافت‌کننده‌ها را برمی‌گرداند."""
    ids = await db.vip_user_ids(exch)
    langs = await db.langs_of(ids)
    cache: dict = {}
    if config.SIGNAL_CHANNEL_ID:
        await _send(bot, config.SIGNAL_CHANNEL_ID, _render(build, "fa", cache))
    for uid in ids:
        await _send(bot, uid, _render(build, langs.get(uid, "fa"), cache))
        await asyncio.sleep(0.05)
    return set(ids)


async def _event(bot: Bot, s, vip_build, free_build, buy: bool):
    """خبر یک رویداد سیگنال: VIPها (اگر سیگنال ارسال‌شده است) + همه‌ی کسانی که در تحلیل دیده‌اند."""
    if s["src"] == "paper":                      # v3 آزمایشی: فقط برای ادمین‌ها
        await _notify_admins(bot, "🧪 <b>آزمایشی</b>\n" + _render(vip_build, "fa", {}))
        return
    sent: set[int] = set()
    if s["broadcast"]:
        sent = await _send_vips(bot, vip_build, s.get("exch") or "toobit")
    viewers = [u for u in await db.viewers(s["id"]) if u not in sent]
    if not viewers:
        return
    vips = set(await db.vip_user_ids())
    stats = await db.stats(30, s.get("exch") or "toobit")
    langs = await db.langs_of(viewers)
    vc, fc = {}, {}

    def free_full():
        return free_build() + "\n\n" + stat_line(stats, s["market"])

    for uid in viewers:
        lang = langs.get(uid, "fa")
        if uid in vips:
            await _send(bot, uid, _render(vip_build, lang, vc))
        else:
            await _send(bot, uid, _render(free_full, lang, fc), K_free(lang, buy))
        await asyncio.sleep(0.05)


def K_free(lang: str, buy: bool):
    with i18n.with_lang(lang):
        return K.free_event(buy)


async def _notify_admins(bot: Bot, text: str):
    for admin in config.ADMIN_IDS:
        await _send(bot, admin, text)


async def breaker_tripped() -> tuple[bool, float]:
    """قطع‌کن: مجموع R آخرین BREAKER_N سیگنال بسته‌ی اسکنر."""
    rows = await db.scan_recent_closed(config.BREAKER_N)
    total = sum(realized_r(r["status"], r["hit_tp"]) for r in rows)
    return (len(rows) >= config.BREAKER_N and total <= config.BREAKER_R), total


async def _update_mode(bot: Bot) -> bool:
    """True = حالت آزمایشی (ارسال به VIPها خاموش). در تغییر وضعیت به ادمین‌ها خبر می‌دهد."""
    if config.SCANNER_PAPER:
        paper, why = True, "حالت آزمایشی دستی (SCANNER_PAPER=1)"
    else:
        tripped, total = await breaker_tripped()
        paper = tripped
        why = f"قطع‌کن: مجموع {config.BREAKER_N} سیگنال اخیر {total:+.1f}R"
    if paper != STATE["paper"]:
        first = STATE["paper"] is None
        STATE["paper"], STATE["paper_reason"] = paper, why
        if paper:
            await _notify_admins(bot, page(head("⏸", "ارسال خودکار به VIPها متوقف شد", why),
                                               "سیگنال‌ها فقط ثبت و پیگیری می‌شن تا نتایج بهتر بشه."))
        elif not first:
            await _notify_admins(bot, page(head("▶️", "ارسال خودکار دوباره فعال شد")))
    return paper


# نسخه: (عنوان، آشکارساز، تارگت ساختاری؟) — همه هم‌جهت با روند تایم‌فریم بالاتر.
# نسخه‌های ۵ و ۶ (تارگت ساختاری) متوقف شدند: در بک‌تست بهتر از تارگت ثابت نبودند.
PAPER = {3: ("ترند لاین + روند بالاتر", det_tl, False),
         4: ("شکست دانچین + روند بالاتر", det_brk, False),
         7: ("پرچم + روند بالاتر", det_flag, False)}


async def scan_v3(bot: Bot) -> int:
    """استراتژی‌های آزمایشی (v3، v4): هم‌جهت با روند تایم‌فریم بالاتر؛ فقط ثبت و اطلاع به ادمین‌ها."""
    new, tf = 0, config.SCAN_TIMEFRAME
    for sym in config.CRYPTO_COINS:
        try:
            open_ = [r for r in await db.open_for("futures", sym, "toobit") if r["src"] == "paper"]
            candles = (await market.klines("futures", sym, tf, 300))[:-1]
            ctx = await get_context("futures", sym, tf)
            cx = Ctx(candles)
            for ver, (title, det, struct) in PAPER.items():
                if any(r["ver"] == ver for r in open_):
                    continue
                last = await db.last_paper_closed("futures", sym, ver)
                if last and last["status"] == "sl" and \
                        (db.now() - last["closed"]).total_seconds() / 3600 < config.COOLDOWN_H:
                    continue
                sig = det(cx, len(candles) - 1)
                if not sig or ctx["htf"] != ("up" if sig["side"] == "LONG" else "down"):
                    continue
                if struct:
                    sig = structural_targets(cx, len(candles) - 1, sig)
                sid = await db.add_signal("futures", sym, tf, sig, broadcast=False, src="paper", ver=ver, exch="toobit")
                new += 1
                await _notify_admins(bot, page(
                    head("🧪", f"سیگنال آزمایشی v{ver}", f"{sym_name('futures', sym)} · {title}"),
                    format_signal_block(sig, "futures", sid), "فقط ثبت و پیگیری می‌شه؛ برای کاربران نمی‌ره."))
        except Exception as e:  # noqa: BLE001
            log.warning("paper %s: %s", sym, e)
        await asyncio.sleep(0.3)
    return new


async def scan_once(bot: Bot, include_forex: bool) -> int:
    paper = await _update_mode(bot)
    stats_by = {ex: await db.stats(30, ex) for ex in config.EXCHANGES}
    jobs = [(ex, mk, c) for ex in config.EXCHANGES for mk in ("spot", "futures")
            if mk in config.EXCH_MARKETS.get(ex, ("spot", "futures")) for c in config.CRYPTO_COINS]
    if include_forex and config.TWELVEDATA_KEY:
        jobs += [("forex", "forex", p) for p in config.FOREX_PAIRS]
    new = 0
    gates: dict[str, int] = {}
    tf = config.SCAN_TIMEFRAME
    fails: dict[str, int] = {}
    for ex, mk, sym in jobs:
        if fails.get(ex, 0) >= 3:
            continue                 # این صرافی الان در دسترس نیست؛ این دور رد می‌شود
        try:
            open_rows = await db.open_for(mk, sym, ex)
            candles = await market.klines(mk, sym, tf, 300, ex=ex)
            fails[ex] = 0
            ctx = await get_context(mk, sym, tf, ex)
            an = analyze(candles[:-1], mk, sym, tf, config.MIN_SCORE,
                         htf=ctx["htf"], regime=ctx["regime"])      # فقط کندل‌های بسته‌شده
            if not an.signal:
                gates[an.blocked or "other"] = gates.get(an.blocked or "other", 0) + 1
                continue
            side = an.signal["side"]
            same = next((r for r in open_rows if r["tf"] == tf and r["side"] == side), None)
            if same:
                # فقط سیگنالِ ساخته‌شده از تحلیل دستی به VIPها اعلام می‌شود
                if same["broadcast"] or same["src"] != "manual" or paper:
                    continue
                await db.promote(same["id"])
                sid, sig = same["id"], sig_from_row(same)
            else:
                if any(r["src"] == "scan" for r in open_rows):
                    continue                     # روی این ارز سیگنال اسکنر باز داریم
                last = await db.last_closed_for(mk, sym, 2, ex)
                if last:
                    hours = (db.now() - last[0]["closed"]).total_seconds() / 3600
                    if last[0]["status"] == "sl" and hours < config.COOLDOWN_H:
                        continue                 # تازه استاپ خورده؛ دنبال همان معامله نمی‌دویم
                    if len(last) == 2 and all(r["status"] == "sl" for r in last) \
                            and hours < 2 * config.COOLDOWN_H:
                        continue
                if await db.open_dir_count(side, ex) >= config.MAX_SAME_DIR:
                    continue                     # همبستگی: همه‌ی ارزها یک شرط‌بندی‌اند
                sid = await db.add_signal(mk, sym, tf, an.signal, broadcast=not paper, src="scan", exch=ex)
                sig = an.signal
            new += 1
            if paper:
                continue
            def text(mk=mk, sym=sym, sig=sig, sid=sid, ex=ex):
                where = f" · {config.EXCH_NAMES.get(ex, ex)}" if ex != "forex" else ""
                return page(head("🦉💎", i18n.tr("شکار جغد", "Owl Hunt"),
                                 f"{sym_name(mk, sym)} · {MARKET_FA[mk]} · {tf}{where}"),
                            format_signal_block(sig, mk, sid), stat_line(stats_by.get(ex, {}), mk), disclaimer())
            await _send_vips(bot, text, ex)
        except Exception as e:  # noqa: BLE001
            log.warning("scan %s %s %s: %s", ex, mk, sym, e)
            fails[ex] = fails.get(ex, 0) + 1
        await asyncio.sleep(8 if mk == "forex" else 0.3)   # Twelve Data: ۸ درخواست در دقیقه
    STATE["gates"] = gates
    if config.V3_PAPER:
        await scan_v3(bot)
    STATE["last_scan"] = db.now()
    return new


async def track_once(bot: Bot, include_forex: bool):
    for s in await db.open_signals():
        mk = s["market"]
        if mk == "forex" and not include_forex:
            continue
        try:
            p = await market.price(mk, s["symbol"], ex=s.get("exch") or "toobit")
        except Exception as e:  # noqa: BLE001
            log.warning("price %s: %s", s["symbol"], e)
            continue
        long_ = s["side"] == "LONG"
        tps = [s["tp1"], s["tp2"], s["tp3"]]
        hit = s["hit_tp"]
        # بعد از تارگت ۱ استاپ روی نقطه ورود است
        stop = s["entry"] if hit >= 1 else s["sl"]
        def ev(kind, **kw):
            return lambda: event_text(kind, s, kw.get("r", 0.0), p, kw.get("n", 0), target=kw.get("target"))

        def evf(kind, **kw):
            return lambda: event_text(kind, s, kw.get("r", 0.0), p, kw.get("n", 0), free=True,
                                      target=kw.get("target"))

        stopped = p <= stop if long_ else p >= stop
        if stopped:
            status = "be" if hit >= 1 else "sl"
            await db.update_signal(s["id"], hit, status, exit_price=p)
            r = realized_r(status, hit, rs_from_row(s))
            kind = "be" if status == "be" else "sl"
            await _event(bot, s, ev(kind, r=r, n=hit), evf(kind, r=r, n=hit), buy=False)
            continue

        new_hit = hit
        while new_hit < 3 and (p >= tps[new_hit] if long_ else p <= tps[new_hit]):
            new_hit += 1
        if new_hit > hit:
            if new_hit == 3:
                await db.update_signal(s["id"], 3, "tp3", exit_price=p)
                r = realized_r("tp3", 3, rs_from_row(s))
                await _event(bot, s, ev("tp3", r=r), evf("tp3", r=r), buy=True)
            else:
                await db.update_signal(s["id"], new_hit)
                tg = tps[new_hit - 1]
                rt = (rs_from_row(s) or (1, 2, 3))[new_hit - 1]
                await _event(bot, s, ev("tp", n=new_hit, target=tg, r=rt),
                             evf("tp", n=new_hit, target=tg, r=rt), buy=True)
            continue

        if db.now() - s["created"] > SIGNAL_TTL:
            await db.update_signal(s["id"], hit, "expired", exit_price=p)
        await asyncio.sleep(0.2)


async def run(bot: Bot):
    loop_n = 0
    while True:
        include_forex = loop_n % FOREX_EVERY == 0
        try:
            await track_once(bot, include_forex)
            await scan_once(bot, include_forex)
        except Exception as e:  # noqa: BLE001
            log.exception("scanner loop: %s", e)
        loop_n += 1
        await asyncio.sleep(config.SCAN_INTERVAL_MIN * 60)
