"""بکاپ شبانه و گزارش روزانه برای ادمین‌ها (به وقت تهران).

بکاپ: یک فایل zip شامل CSV همه‌ی جدول‌های gufo_ که فقط به آیدی‌های ADMIN_IDS ارسال می‌شود
(حاوی اطلاعات کاربران و پرداخت‌هاست؛ آن را برای کسی نفرستید).
"""
import asyncio
import csv
import io
import logging
import zipfile
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.types import BufferedInputFile

import config
import db
from strategy.results import group, merge, winrate

log = logging.getLogger("backup")


async def build_backup() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for table in db.BACKUP_TABLES:
            cols, rows = await db.fetch_table(table)
            sio = io.StringIO()
            w = csv.writer(sio)
            w.writerow(cols)
            w.writerows(rows)
            z.writestr(f"{table}.csv", "﻿" + sio.getvalue())   # BOM برای فارسی در اکسل
    return buf.getvalue()


async def send_backup(bot: Bot):
    if not config.ADMIN_IDS:
        return
    data = await build_backup()
    stamp = datetime.now(config.TZ)
    name = f"gufo_backup_{stamp:%Y-%m-%d_%H%M}.zip"
    for admin in config.ADMIN_IDS:
        try:
            await bot.send_document(
                admin, BufferedInputFile(data, filename=name),
                caption=f"🗄 بکاپ {stamp:%Y-%m-%d %H:%M} (تهران)\n"
                        "⚠️ شامل اطلاعات کاربران و پرداخت‌هاست؛ جای امن نگه دارید.")
        except Exception as e:  # noqa: BLE001
            log.warning("backup to %s failed: %s", admin, e)


async def send_report(bot: Bot):
    if not config.ADMIN_IDS:
        return
    r = await db.report_24h()
    rows = await db.closed_rows(1)
    from reports import PAPER_TITLES
    main = merge(group([x for x in rows if x["src"] != "paper"], lambda x: x["market"]).values())
    lines = [f"📋 <b>گزارش ۲۴ ساعت اخیر</b>\n",
             f"👥 کاربر جدید: {r['new_users']} (کل {r['users']})",
             f"💎 VIP فعال: {r['vips']}",
             f"💰 فروش: {r['sales']} مورد · {r['stars']} ⭐\n",
             "🦉 <b>شکار جغد (v2 · سیگنال اصلی)</b>",
             f"🔔 جدید: {r['opened']} · باز: {r['open_now']}",
             f"✅ بسته‌شده: {main['total']} · برد {winrate(main)}٪ · {main['r']:+.1f}R\n",
             f"🧪 <b>آزمایشی (فقط ادمین)</b> · جدید {r['paper_opened']} · باز {r['paper_open']}"]
    for ver, title in PAPER_TITLES.items():
        pv = merge(group([x for x in rows if x["src"] == "paper" and x["ver"] == ver],
                         lambda x: x["market"]).values())
        if pv["total"]:
            lines.append(f"▫️ {title}: {pv['total']} بسته · برد {winrate(pv)}٪ · {pv['r']:+.1f}R")
    text = "\n".join(lines)
    for admin in config.ADMIN_IDS:
        try:
            await bot.send_message(admin, text)
        except Exception as e:  # noqa: BLE001
            log.warning("report to %s failed: %s", admin, e)


def _next(hour: int, now: datetime) -> datetime:
    t = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    return t if t > now else t + timedelta(days=1)


async def run(bot: Bot):
    """منتظر ساعت بعدی می‌ماند (بکاپ یا گزارش) و کار را انجام می‌دهد."""
    while True:
        now = datetime.now(config.TZ)
        when, name = min((_next(config.BACKUP_HOUR, now), "backup"),
                         (_next(config.REPORT_HOUR, now), "report"))
        await asyncio.sleep(max(1.0, (when - now).total_seconds()))
        try:
            if name == "backup":
                await send_backup(bot)
            else:
                await send_report(bot)
        except Exception as e:  # noqa: BLE001
            log.exception("%s failed: %s", name, e)
        await asyncio.sleep(5)   # جلوگیری از اجرای دوباره در همان ثانیه
