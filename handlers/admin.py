"""بخش ادمین.

/admin                     آمار کلی
/givevip <user_id> <days>  دادن VIP دستی
/takevip <user_id> <days>  کم کردن روز VIP
/refund <user_id> <charge_id>  بازگرداندن استارز
/broadcast                 روی یک پیام ریپلای کنید تا برای همه ارسال شود
/broadcast_vip             ارسال فقط برای VIPها
/scan                      اجرای دستی اسکنر
"""
import asyncio

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

import config
import db

router = Router()
router.message.filter(lambda m: m.from_user and m.from_user.id in config.ADMIN_IDS)


@router.message(Command("admin"))
async def admin(m: Message):
    s = await db.admin_stats()
    await m.answer(
        "👑 <b>پنل ادمین</b>\n\n"
        f"👥 کاربران: {s['users']}  (امروز +{s['new_today']})\n"
        f"💎 VIP فعال: {s['vips']}\n"
        f"⭐ درآمد کل: {s['stars_total']} | ۳۰ روز: {s['stars_month']}\n"
        f"🔔 سیگنال باز: {s['open_signals']}\n\n"
        + (__doc__.split("\n\n", 1)[1]))


@router.message(Command("givevip"))
async def givevip(m: Message, command: CommandObject, bot: Bot):
    try:
        uid, days = map(int, command.args.split())
    except (AttributeError, ValueError):
        return await m.answer("فرمت: /givevip 123456 30")
    if not await db.get_user(uid):
        return await m.answer("این کاربر هنوز ربات را استارت نکرده.")
    until = await db.add_vip(uid, days)
    await m.answer(f"✅ VIP کاربر {uid} تا {until:%Y-%m-%d} تمدید شد.")
    try:
        await bot.send_message(uid, f"🎁 اشتراک VIP شما تا {until:%Y-%m-%d} فعال شد!")
    except Exception:  # noqa: BLE001
        pass


@router.message(Command("takevip"))
async def takevip(m: Message, command: CommandObject):
    try:
        uid, days = map(int, command.args.split())
    except (AttributeError, ValueError):
        return await m.answer("فرمت: /takevip 123456 30")
    await db.remove_vip_days(uid, days)
    await m.answer("✅ انجام شد.")


@router.message(Command("refund"))
async def refund(m: Message, command: CommandObject, bot: Bot):
    try:
        uid_s, charge = command.args.split()
        uid = int(uid_s)
    except (AttributeError, ValueError):
        return await m.answer("فرمت: /refund 123456 CHARGE_ID")
    pay = await db.get_payment(charge)
    if not pay or pay["user_id"] != uid or pay["refunded"]:
        return await m.answer("پرداخت پیدا نشد یا قبلاً برگشت خورده.")
    try:
        await bot.refund_star_payment(user_id=uid, telegram_payment_charge_id=charge)
    except Exception as e:  # noqa: BLE001
        return await m.answer(f"❌ خطا: {e}")
    await db.mark_refunded(charge)
    await db.remove_vip_days(uid, config.PLANS[pay["plan"]]["days"])
    await m.answer("✅ استارز برگشت داده شد و VIP مربوطه کم شد.")


async def _broadcast(m: Message, bot: Bot, ids: list[int]):
    if not m.reply_to_message:
        return await m.answer("روی پیامی که می‌خواهید ارسال شود ریپلای کنید.")
    ok = fail = 0
    status = await m.answer(f"⏳ ارسال به {len(ids)} نفر...")
    for uid in ids:
        try:
            await bot.copy_message(uid, m.chat.id, m.reply_to_message.message_id)
            ok += 1
        except Exception:  # noqa: BLE001
            fail += 1
            await db.mark_blocked(uid)
        await asyncio.sleep(0.05)   # رعایت محدودیت ارسال تلگرام
    await status.edit_text(f"✅ ارسال شد: {ok} | ناموفق: {fail}")


@router.message(Command("broadcast"))
async def broadcast(m: Message, bot: Bot):
    await _broadcast(m, bot, await db.all_user_ids())


@router.message(Command("broadcast_vip"))
async def broadcast_vip(m: Message, bot: Bot):
    await _broadcast(m, bot, await db.vip_user_ids())


@router.message(Command("scan"))
async def scan_now(m: Message, bot: Bot):
    from scanner import scan_once
    await m.answer("⏳ اسکن دستی شروع شد...")
    n = await scan_once(bot, include_forex=True)
    await m.answer(f"✅ اسکن تمام شد. سیگنال جدید: {n}")
