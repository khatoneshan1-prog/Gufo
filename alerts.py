"""بررسی هشدارهای قیمت (هر ۶۰ ثانیه) و خبر دادن به کاربر."""
import asyncio
import logging

from aiogram import Bot

import db
from data import market
from ui import card, head, page, price

log = logging.getLogger("alerts")


async def check_once(bot: Bot) -> int:
    rows = await db.active_alerts()
    prices: dict[str, float] = {}
    fired = 0
    for a in rows:
        sym = a["symbol"]
        try:
            if sym not in prices:
                prices[sym] = await market.price("spot", sym)
        except Exception as e:  # noqa: BLE001
            log.warning("price %s: %s", sym, e)
            continue
        p = prices[sym]
        if (p >= a["target"]) if a["direction"] == "above" else (p <= a["target"]):
            await db.fire_alert(a["id"])
            fired += 1
            try:
                await bot.send_message(a["user_id"], page(
                    head("🔔", "هشدار قیمت", f"{sym}/USDT"),
                    card([f"🎯 هدف: {price(a['target'])}", f"💰 قیمت الان: {price(p)}"])))
            except Exception as e:  # noqa: BLE001
                log.warning("alert send %s: %s", a["user_id"], e)
    return fired


async def run(bot: Bot):
    while True:
        try:
            await check_once(bot)
        except Exception as e:  # noqa: BLE001
            log.exception("alerts loop: %s", e)
        await asyncio.sleep(60)
