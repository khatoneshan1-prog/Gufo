"""اسکنر خودکار: پیدا کردن سیگنال جدید و پیگیری تارگت/استاپ سیگنال‌های باز."""
import asyncio
import logging
from datetime import timedelta

from aiogram import Bot

import config
import db
from data import market
from strategy.signals import MARKET_FA, analyze, fmt, format_signal_block

log = logging.getLogger("scanner")
SIGNAL_TTL = timedelta(days=7)        # سیگنال بعد از ۷ روز بدون نتیجه منقضی می‌شود
FOREX_EVERY = 4                       # فارکس هر ۴ دور اسکن (محدودیت API رایگان)


async def _send_vips(bot: Bot, text: str):
    targets = await db.vip_user_ids()
    if config.SIGNAL_CHANNEL_ID:
        targets = [config.SIGNAL_CHANNEL_ID] + targets
    for uid in targets:
        try:
            await bot.send_message(uid, text)
        except Exception:  # noqa: BLE001
            if isinstance(uid, int):
                await db.mark_blocked(uid)
        await asyncio.sleep(0.05)


def _name(mk, sym):
    return sym if mk == "forex" else f"{sym}/USDT"


async def scan_once(bot: Bot, include_forex: bool) -> int:
    jobs = [("spot", c) for c in config.CRYPTO_COINS] + \
           [("futures", c) for c in config.CRYPTO_COINS]
    if include_forex and config.TWELVEDATA_KEY:
        jobs += [("forex", p) for p in config.FOREX_PAIRS]
    new = 0
    tf = config.SCAN_TIMEFRAME
    for mk, sym in jobs:
        try:
            if await db.has_open_signal(mk, sym):
                continue
            candles = await market.klines(mk, sym, tf, 300)
            an = analyze(candles[:-1], mk, sym, tf, config.MIN_SCORE)  # فقط کندل‌های بسته‌شده
            if not an.signal:
                continue
            sid = await db.add_signal(mk, sym, tf, an.signal)
            new += 1
            text = (f"🆕 <b>سیگنال #{sid}</b> | {_name(mk, sym)} | {MARKET_FA[mk]} | {tf}\n\n"
                    + format_signal_block(an.signal, mk)
                    + "\n\n⚠️ <i>توصیه مالی نیست؛ مدیریت سرمایه را رعایت کنید.</i>")
            await _send_vips(bot, text)
        except Exception as e:  # noqa: BLE001
            log.warning("scan %s %s: %s", mk, sym, e)
        await asyncio.sleep(8 if mk == "forex" else 0.3)   # Twelve Data: ۸ درخواست در دقیقه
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
        name = f"#{s['id']} {_name(mk, s['symbol'])}"

        stopped = p <= stop if long_ else p >= stop
        if stopped:
            status = "be" if hit >= 1 else "sl"
            await db.update_signal(s["id"], hit, status)
            msg = (f"⚪️ {name}: ریسک‌فری بسته شد (بعد از تارگت {hit})." if status == "be"
                   else f"🛑 {name}: حد ضرر خورد ({fmt(stop)}).")
            await _send_vips(bot, msg)
            continue

        new_hit = hit
        while new_hit < 3 and (p >= tps[new_hit] if long_ else p <= tps[new_hit]):
            new_hit += 1
        if new_hit > hit:
            if new_hit == 3:
                await db.update_signal(s["id"], 3, "tp3")
                await _send_vips(bot, f"🏆 {name}: هر ۳ تارگت خورد! سیگنال بسته شد.")
            else:
                await db.update_signal(s["id"], new_hit)
                await _send_vips(bot, f"✅ {name}: تارگت {new_hit} خورد ({fmt(tps[new_hit-1])}). "
                                      "استاپ را به نقطه ورود ببرید.")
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
