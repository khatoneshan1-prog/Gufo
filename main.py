import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

import alerts
import backup
import config
import db
import lang_mw
import scanner
from data import market
from handlers import admin, payment, tools, user


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if not config.BOT_TOKEN or not config.DATABASE_URL:
        raise SystemExit("BOT_TOKEN و DATABASE_URL را تنظیم کنید.")

    await db.init()
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.message.outer_middleware(lang_mw.middleware)
    dp.callback_query.outer_middleware(lang_mw.middleware)
    dp.pre_checkout_query.outer_middleware(lang_mw.middleware)
    dp.include_routers(admin.router, payment.router, user.router, tools.router)

    await bot.set_my_commands([
        BotCommand(command="start", description="منوی اصلی"),
        BotCommand(command="risk", description="ماشین‌حساب ریسک"),
        BotCommand(command="alert", description="هشدار قیمت"),
        BotCommand(command="help", description="راهنما"),
        BotCommand(command="paysupport", description="پشتیبانی پرداخت"),
        BotCommand(command="terms", description="قوانین"),
    ])

    tasks = [asyncio.create_task(scanner.run(bot)), asyncio.create_task(backup.run(bot)),
             asyncio.create_task(alerts.run(bot))]
    try:
        await dp.start_polling(bot)
    finally:
        for t in tasks:
            t.cancel()
        await market.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
