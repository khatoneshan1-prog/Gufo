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
from data import market
from data.context import get_context
from strategy.results import realized_r
from strategy.signals import (MARKET_FA, SIDE_FA, analyze, fmt, format_signal_block,
                              sig_from_row, stat_line, sym_name)

log = logging.getLogger("scanner")
SIGNAL_TTL = timedelta(days=7)        # سیگنال بعد از ۷ روز بدون نتیجه منقضی می‌شود
FOREX_EVERY = 4                       # فارکس هر ۴ دور اسکن (محدودیت API رایگان)

STATE = {"last_scan": None, "paper": None, "paper_reason": ""}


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


async def _send_vips(bot: Bot, text: str) -> set[int]:
    """برای همه‌ی VIPها (و ادمین‌ها) و کانال؛ مجموعه‌ی دریافت‌کننده‌ها را برمی‌گرداند."""
    ids = await db.vip_user_ids()
    if config.SIGNAL_CHANNEL_ID:
        await _send(bot, config.SIGNAL_CHANNEL_ID, text)
    for uid in ids:
        await _send(bot, uid, text)
        await asyncio.sleep(0.05)
    return set(ids)


async def _event(bot: Bot, s, vip_text: str, free_text: str, buy: bool):
    """خبر یک رویداد سیگنال: VIPها (اگر سیگنال ارسال‌شده است) + همه‌ی کسانی که در تحلیل دیده‌اند."""
    sent: set[int] = set()
    if s["broadcast"]:
        sent = await _send_vips(bot, vip_text)
    viewers = [u for u in await db.viewers(s["id"]) if u not in sent]
    if not viewers:
        return
    vips = set(await db.vip_user_ids())
    free_text = free_text + "\n" + stat_line(await db.stats(30), s["market"])
    for uid in viewers:
        if uid in vips:
            await _send(bot, uid, vip_text)
        else:
            await _send(bot, uid, free_text, K.free_event(buy))
        await asyncio.sleep(0.05)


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
            await _notify_admins(bot, f"⏸ <b>ارسال خودکار به VIPها متوقف شد</b>\n{why}\n"
                                      "سیگنال‌ها فقط ثبت و پیگیری می‌شن تا نتایج بهتر بشه.")
        elif not first:
            await _notify_admins(bot, "▶️ ارسال خودکار سیگنال به VIPها دوباره فعال شد.")
    return paper


async def scan_once(bot: Bot, include_forex: bool) -> int:
    paper = await _update_mode(bot)
    stats = await db.stats(30)
    jobs = [("spot", c) for c in config.CRYPTO_COINS] + \
           [("futures", c) for c in config.CRYPTO_COINS]
    if include_forex and config.TWELVEDATA_KEY:
        jobs += [("forex", p) for p in config.FOREX_PAIRS]
    new = 0
    tf = config.SCAN_TIMEFRAME
    for mk, sym in jobs:
        try:
            open_rows = await db.open_for(mk, sym)
            candles = await market.klines(mk, sym, tf, 300)
            ctx = await get_context(mk, sym, tf)
            an = analyze(candles[:-1], mk, sym, tf, config.MIN_SCORE,
                         htf=ctx["htf"], regime=ctx["regime"])      # فقط کندل‌های بسته‌شده
            if not an.signal:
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
                last = await db.last_closed_for(mk, sym, 2)
                if last:
                    hours = (db.now() - last[0]["closed"]).total_seconds() / 3600
                    if last[0]["status"] == "sl" and hours < config.COOLDOWN_H:
                        continue                 # تازه استاپ خورده؛ دنبال همان معامله نمی‌دویم
                    if len(last) == 2 and all(r["status"] == "sl" for r in last) \
                            and hours < 2 * config.COOLDOWN_H:
                        continue
                if await db.open_dir_count(side) >= config.MAX_SAME_DIR:
                    continue                     # همبستگی: همه‌ی ارزها یک شرط‌بندی‌اند
                sid = await db.add_signal(mk, sym, tf, an.signal, broadcast=not paper, src="scan")
                sig = an.signal
            new += 1
            if paper:
                continue
            text = (f"🆕 <b>شکار جغد</b> 🦉 · {sym_name(mk, sym)} · {MARKET_FA[mk]} · {tf}\n\n"
                    + format_signal_block(sig, mk, sid) + "\n\n" + stat_line(stats, mk)
                    + "\n<i>⚠️ توصیه مالی نیست؛ مدیریت سرمایه با خودتان.</i>")
            await _send_vips(bot, text)
        except Exception as e:  # noqa: BLE001
            log.warning("scan %s %s: %s", mk, sym, e)
        await asyncio.sleep(8 if mk == "forex" else 0.3)   # Twelve Data: ۸ درخواست در دقیقه
    STATE["last_scan"] = db.now()
    return new


async def track_once(bot: Bot, include_forex: bool):
    for s in await db.open_signals():
        mk = s["market"]
        if mk == "forex" and not include_forex:
            continue
        try:
            p = await market.price(mk, s["symbol"])
        except Exception as e:  # noqa: BLE001
            log.warning("price %s: %s", s["symbol"], e)
            continue
        long_ = s["side"] == "LONG"
        tps = [s["tp1"], s["tp2"], s["tp3"]]
        hit = s["hit_tp"]
        # بعد از تارگت ۱ استاپ روی نقطه ورود است
        stop = s["entry"] if hit >= 1 else s["sl"]
        tag = f"#{s['id']} {sym_name(mk, s['symbol'])}"
        side = SIDE_FA[s["side"]].split(" ")[1]      # LONG / SHORT
        seen = f"سیگنال {tag} {side} که دیدی"

        stopped = p <= stop if long_ else p >= stop
        if stopped:
            status = "be" if hit >= 1 else "sl"
            await db.update_signal(s["id"], hit, status, exit_price=p)
            r = realized_r(status, hit)
            if status == "be":
                await _event(bot, s,
                             f"⚪️ {tag}: بعد از تارگت {hit} ریسک‌فری بسته شد · {r:+.1f}R",
                             f"⚪️ {seen}، بعد از تارگت {hit} ریسک‌فری بسته شد ({r:+.1f}R).",
                             buy=False)
            else:
                await _event(bot, s,
                             f"🛑 {tag}: حد ضرر خورد ({fmt(stop)}) · {r:+.1f}R",
                             f"🛑 {seen}، به حد ضرر خورد ({r:+.1f}R).\n"
                             "همه‌ی نتایج، برد و باخت، شفاف اعلام می‌شه.",
                             buy=False)
            continue

        new_hit = hit
        while new_hit < 3 and (p >= tps[new_hit] if long_ else p <= tps[new_hit]):
            new_hit += 1
        if new_hit > hit:
            if new_hit == 3:
                await db.update_signal(s["id"], 3, "tp3", exit_price=p)
                r = realized_r("tp3", 3)
                await _event(bot, s,
                             f"🏆 {tag}: هر ۳ تارگت خورد! سیگنال بسته شد · {r:+.1f}R",
                             f"🏆 {seen}، هر ۳ تارگت رو زد ({r:+.1f}R)!\n"
                             "🔒 ورود و تارگت‌ها برات قفل بود؛ با VIP از اول همراهش باش.",
                             buy=True)
            else:
                await db.update_signal(s["id"], new_hit)
                await _event(bot, s,
                             f"✅ {tag}: تارگت {new_hit} خورد ({fmt(tps[new_hit - 1])}). "
                             "استاپ را روی ورود بگذارید.",
                             f"✅ {seen}، تارگت {new_hit} رو زد!\n"
                             "🔒 ورود و استاپ برات قفل بود؛ با VIP از اول همراهش باش.",
                             buy=True)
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
