"""بررسی هشدارهای قیمت (هر ۶۰ ثانیه) و خبر دادن به کاربر."""
import asyncio
import logging

from aiogram import Bot

import db
import i18n
from i18n import tr
from data import market
from ui import card, head, page, price

log = logging.getLogger("alerts")


async def check_once(bot: Bot) -> int:
    rows = await db.active_alerts()
    prices: dict[tuple, float] = {}
    fired = 0
    for a in rows:
        sym = a["symbol"]
        ex = a.get("exch") or "toobit"
        try:
            if (ex, sym) not in prices:
                prices[(ex, sym)] = await market.price("spot", sym, ex=ex)
        except Exception as e:  # noqa: BLE001
            log.warning("price %s: %s", sym, e)
            continue
        p = prices[(ex, sym)]
        if (p >= a["target"]) if a["direction"] == "above" else (p <= a["target"]):
            await db.fire_alert(a["id"])
            fired += 1
            try:
                lang = (await db.langs_of([a["user_id"]]))[a["user_id"]]
                with i18n.with_lang(lang):
                    text = page(head("🔔", tr("هشدار قیمت", "Price alert"), f"{sym}/USDT"),
                                card([tr(f"🎯 هدف: {price(a['target'])}", f"🎯 Target: {price(a['target'])}"),
                                      tr(f"💰 قیمت الان: {price(p)}", f"💰 Price now: {price(p)}")]))
                await bot.send_message(a["user_id"], text)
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
