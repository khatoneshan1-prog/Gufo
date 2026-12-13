"""اسکنر خودکار (شکار جغد): پیدا کردن سیگنال جدید و پیگیری تارگت/استاپ سیگنال‌های باز.

سیگنال‌ها دو منشأ دارند:
  broadcast=True   اسکنر ساخته و برای همه‌ی VIPها (و کانال) فرستاده شده
  broadcast=False  از تحلیل دستی یک کاربر ساخته شده؛ فقط به کسانی که دیده‌اند خبر می‌رسد
کاربر رایگانی که سیگنالی را (با ورود قفل‌شده) دیده، بعداً از نتیجه‌اش باخبر می‌شود: چه برد، چه باخت.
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
from strategy.results import realized_r
from strategy.signals import (MARKET_FA, SIDE_FA, analyze, fmt, format_signal_block,
                              sig_from_row, sym_name)

log = logging.getLogger("scanner")
SIGNAL_TTL = timedelta(days=7)        # سیگنال بعد از ۷ روز بدون نتیجه منقضی می‌شود
FOREX_EVERY = 4                       # فارکس هر ۴ دور اسکن (محدودیت API رایگان)

STATE = {"last_scan": None}           # زمان آخرین اسکن (برای نمایش در «شکار جغد»)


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
    """خبر یک رویداد سیگنال: VIPها (اگر سیگنال اسکنر است) + همه‌ی کسانی که در تحلیل دیده‌اند."""
    sent: set[int] = set()
    if s["broadcast"]:
        sent = await _send_vips(bot, vip_text)
    vips = set(await db.vip_user_ids())
    for uid in await db.viewers(s["id"]):
        if uid in sent:
            continue
        if uid in vips:
            await _send(bot, uid, vip_text)
        else:
            await _send(bot, uid, free_text, K.free_event(buy))
        await asyncio.sleep(0.05)


async def scan_once(bot: Bot, include_forex: bool) -> int:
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
            an = analyze(candles[:-1], mk, sym, tf, config.MIN_SCORE)  # فقط کندل‌های بسته‌شده
            if not an.signal:
                continue
            same = next((r for r in open_rows
                         if r["tf"] == tf and r["side"] == an.signal["side"]), None)
            if same:
                if same["broadcast"]:
                    continue
                # همین سیگنال قبلاً از تحلیل دستی ساخته شده؛ حالا برای VIPها هم اعلام می‌شود
                await db.promote(same["id"])
                sid, sig = same["id"], sig_from_row(same)
            elif any(r["broadcast"] for r in open_rows):
                continue
            else:
                sid, sig = await db.add_signal(mk, sym, tf, an.signal, broadcast=True), an.signal
            new += 1
            text = (f"🆕 <b>شکار جغد</b> 🦉 · {sym_name(mk, sym)} · {MARKET_FA[mk]} · {tf}\n\n"
                    + format_signal_block(sig, mk, sid)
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
            await db.update_signal(s["id"], hit, status)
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
                await db.update_signal(s["id"], 3, "tp3")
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
            await db.update_signal(s["id"], hit, "expired")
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
