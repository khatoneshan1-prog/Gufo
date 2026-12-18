"""بخش ادمین (فقط آیدی‌های ADMIN_IDS)."""
import asyncio

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

import config
import db

router = Router()
router.message.filter(lambda m: m.from_user and m.from_user.id in config.ADMIN_IDS)

ADMIN_HELP = (
    "/exch — تست دسترسی به صرافی‌ها\n"
    "/givevip id days — دادن VIP (حتی به کسی که هنوز ربات را استارت نکرده)\n"
    "/takevip id days — کم کردن روز VIP\n"
    "/refund id charge_id — بازگرداندن استارز\n"
    "/broadcast — روی یک پیام ریپلای کنید تا برای همه ارسال شود\n"
    "/broadcast_vip — همان، فقط برای VIPها\n"
    "/scan — اسکن دستی بازار\n"
    "/backup — بکاپ همین الان\n"
    "/report — گزارش ۲۴ ساعت اخیر\n"
    "/manual — عملکرد تحلیل‌های دستی در برابر اسکنر\n"
    "/backtest [روز] [تایم‌فریم] — بک‌تست روی دیتای واقعی توبیت (پیش‌فرض: 90 1h)\n"
    "/v3 — عملکرد زنده‌ی استراتژی آزمایشی v3 (ترند لاین + روند بالاتر)\n"
    "/lab [روز] [تایم‌فریم] — مقایسه‌ی حمایت/مقاومت، اوردر بلاک، ترند لاین، ICT، RTM و ..."
)


@router.message(Command("admin"))
async def admin(m: Message):
    s = await db.admin_stats()
    await m.answer(
        "👑 <b>پنل ادمین</b>\n\n"
        f"👥 کاربران: {s['users']}  (امروز +{s['new_today']})\n"
        f"💎 VIP فعال: {s['vips']}\n"
        f"⭐ درآمد کل: {s['stars_total']} | ۳۰ روز: {s['stars_month']}\n"
        f"🔔 سیگنال باز: {s['open_signals']}\n\n" + ADMIN_HELP)


@router.message(Command("givevip"))
async def givevip(m: Message, command: CommandObject, bot: Bot):
    try:
        uid, days = map(int, command.args.split())
    except (AttributeError, ValueError):
        return await m.answer("فرمت: /givevip 123456 30")
    await db.ensure_user(uid)
    until = await db.add_vip(uid, days)
    note = ""
    try:
        await bot.send_message(uid, f"🎁 اشتراک VIP شما تا {until.astimezone(config.TZ):%Y-%m-%d} فعال شد!")
    except Exception:  # noqa: BLE001
        note = "\n(پیام به کاربر نرسید؛ احتمالاً هنوز ربات را استارت نکرده، ولی VIP ثبت شد.)"
    await m.answer(f"✅ VIP کاربر {uid} تا {until.astimezone(config.TZ):%Y-%m-%d} فعال است.{note}")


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
    from scanner import STATE
    from strategy.signals import GATE_FA
    gates = sorted(STATE.get("gates", {}).items(), key=lambda kv: -kv[1])
    why = "\n".join(f"▫️ {GATE_FA.get(k, 'شرایط کامل نشده')}: {v} نماد" for k, v in gates)
    mode = "⏸ حالت آزمایشی (به VIPها نمی‌رود)" if STATE.get("paper") else "▶️ ارسال به VIPها فعاله"
    await m.answer(f"✅ اسکن تمام شد. سیگنال جدید: {n}\n{mode}\n\n"
                   f"🔍 <b>چرا بقیه‌ی نمادها سیگنال نگرفتن</b>\n{why or '—'}")


@router.message(Command("exch"))
async def exch_test(m: Message):
    """تست دسترسی ربات (از سرور Railway) به داده‌ی هر صرافی."""
    from data import market
    await m.answer("⏳ تست دسترسی به صرافی‌ها...")
    lines = []
    for ex in config.EXCHANGES:
        for mk in config.EXCH_MARKETS.get(ex, ("spot", "futures")):
            try:
                k = await market.klines(mk, "BTC", "1h", 300, ex=ex)
                p = await market.price(mk, "BTC", ex=ex)
                lines.append(f"✅ {ex} {mk}: {len(k)} کندل · قیمت {p:,.2f}")
            except Exception as e:  # noqa: BLE001
                lines.append(f"❌ {ex} {mk}: {str(e)[:120]}")
    await m.answer("🏦 <b>وضعیت صرافی‌ها</b>\n" + "\n".join(lines))


@router.message(Command("backup"))
async def backup_now(m: Message, bot: Bot):
    import backup
    await m.answer("⏳ در حال ساخت بکاپ...")
    await backup.send_backup(bot)


@router.message(Command("report"))
async def report_now(m: Message, bot: Bot):
    import backup
    await backup.send_report(bot)


@router.message(Command("manual"))
async def manual_stats(m: Message):
    import reports
    await m.answer(await reports.admin_breakdown())


@router.message(Command("backtest"))
async def backtest_cmd(m: Message, command: CommandObject):
    import backtest
    days, tf = 90, "1h"
    for part in (command.args or "").split():
        if part.isdigit():
            days = int(part)
        elif part in backtest.TF_MS and part != "1d":
            tf = part
    days = max(14, min(days, 365 if tf != "15m" else 30))
    status = await m.answer(f"⏳ بک‌تست {days} روزه روی {tf} شروع شد؛ چند دقیقه طول می‌کشه...")

    async def progress(text: str):
        try:
            await status.edit_text(f"⏳ {text}")
        except Exception:  # noqa: BLE001
            pass
    try:
        result = await backtest.run(days, tf, progress)
    except Exception as e:  # noqa: BLE001
        return await status.edit_text(f"❌ بک‌تست ناموفق: <code>{e}</code>")
    await status.edit_text(result)


@router.message(Command("lab"))
async def lab_cmd(m: Message, command: CommandObject):
    import backtest
    days, tf = 120, "1h"
    for part in (command.args or "").split():
        if part.isdigit():
            days = int(part)
        elif part in backtest.TF_MS and part != "1d":
            tf = part
    days = max(30, min(days, 365 if tf != "15m" else 30))
    status = await m.answer(f"⏳ آزمایشگاه {days} روزه روی {tf} شروع شد؛ چند دقیقه طول می‌کشه...")

    async def progress(text: str):
        try:
            await status.edit_text(f"⏳ {text}")
        except Exception:  # noqa: BLE001
            pass
    try:
        result = await backtest.run_lab(days, tf, progress)
    except Exception as e:  # noqa: BLE001
        return await status.edit_text(f"❌ آزمایشگاه ناموفق: <code>{e}</code>")
    chunks, cur = [], ""
    for line in result.split("\n"):
        if len(cur) + len(line) + 1 > 3800:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    chunks.append(cur)
    await status.edit_text(chunks[0])
    for extra in chunks[1:]:
        await m.answer(extra)



@router.message(Command("v3"))
async def v3_cmd(m: Message):
    import reports
    await m.answer(await reports.v3_report())
