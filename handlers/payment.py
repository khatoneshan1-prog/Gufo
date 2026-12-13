"""پرداخت با تلگرام استارز (ارز XTR)."""
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

import config
import db
import keyboards as K

router = Router()

VIP_TEXT = (
    "💎 <b>اشتراک VIP</b>\n\n"
    "✅ تحلیل نامحدود در همه بازارها\n"
    "✅ نقطه ورود، حد ضرر و ۳ تارگت\n"
    "✅ اهرم پیشنهادی برای فیوچرز\n"
    "✅ ارسال خودکار سیگنال‌های جدید به پیوی شما\n"
    "✅ اطلاع‌رسانی خوردن تارگت و استاپ\n\n"
    "پرداخت با ⭐ استارز تلگرام. یک پلن انتخاب کنید:"
)


@router.callback_query(F.data == "vip")
async def vip_menu(cb: CallbackQuery):
    await cb.message.edit_text(VIP_TEXT, reply_markup=K.plans())
    await cb.answer()


@router.callback_query(F.data.startswith("buy:"))
async def buy(cb: CallbackQuery, bot: Bot):
    key = cb.data.split(":")[1]
    plan = config.PLANS.get(key)
    if not plan:
        return await cb.answer("پلن نامعتبر", show_alert=True)
    await bot.send_invoice(
        chat_id=cb.from_user.id,
        title=plan["title"],
        description=f"دسترسی VIP ربات سیگنال به مدت {plan['days']} روز",
        payload=f"vip:{key}",
        currency="XTR",                 # استارز
        provider_token="",              # برای استارز خالی می‌ماند
        prices=[LabeledPrice(label=plan["title"], amount=plan["stars"])],
    )
    await cb.answer()


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = q.invoice_payload.startswith("vip:") and \
        q.invoice_payload.split(":")[1] in config.PLANS
    await q.answer(ok=ok, error_message=None if ok else "پلن نامعتبر است")


@router.message(F.successful_payment)
async def paid(m: Message, bot: Bot):
    sp = m.successful_payment
    key = sp.invoice_payload.split(":")[1]
    plan = config.PLANS[key]
    await db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.full_name)
    await db.add_payment(m.from_user.id, key, sp.total_amount, sp.telegram_payment_charge_id)
    until = await db.add_vip(m.from_user.id, plan["days"])
    await m.answer(f"🎉 پرداخت موفق!\n💎 VIP شما تا <b>{until:%Y-%m-%d}</b> فعال شد.\n"
                   "از این به بعد سیگنال‌های جدید خودکار برایتان ارسال می‌شود.",
                   reply_markup=K.main_menu(True))
    for admin in config.ADMIN_IDS:
        try:
            await bot.send_message(
                admin, f"💰 خرید جدید: {plan['title']} — {sp.total_amount} ⭐\n"
                       f"کاربر: {m.from_user.full_name} (<code>{m.from_user.id}</code>)\n"
                       f"charge_id: <code>{sp.telegram_payment_charge_id}</code>")
        except Exception:  # noqa: BLE001
            pass


# تلگرام برای بات‌هایی که استارز می‌فروشند این دو دستور را لازم می‌داند
@router.message(Command("paysupport"))
async def paysupport(m: Message):
    await m.answer("🛟 <b>پشتیبانی پرداخت</b>\n\nاگر در پرداخت یا فعال‌سازی VIP مشکلی داشتید، "
                   "آیدی عددی خود (از بخش «حساب من») و زمان پرداخت را برای ادمین بفرستید.")


@router.message(Command("terms"))
async def terms(m: Message):
    await m.answer(
        "📜 <b>قوانین</b>\n\n"
        "• تحلیل‌ها و سیگنال‌ها خودکار و صرفاً آموزشی‌اند و توصیه مالی نیستند.\n"
        "• مسئولیت هر معامله و سود و زیان آن با خود کاربر است.\n"
        "• اشتراک VIP پس از پرداخت بلافاصله فعال می‌شود.\n"
        "• در صورت مشکل فنی از طرف ربات، استارز از طریق /paysupport بازگردانده می‌شود.")
