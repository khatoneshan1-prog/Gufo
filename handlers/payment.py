"""پرداخت با تلگرام استارز (ارز XTR)."""
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

import config
import db
import keyboards as K
from ui import card, head, ltr, page
import texts
from i18n import tr, with_lang

router = Router()

@router.callback_query(F.data == "vip")
async def vip_menu(cb: CallbackQuery):
    await cb.message.edit_text(texts.vip_text(), reply_markup=K.plans())
    await cb.answer()


@router.callback_query(F.data.startswith("buy:"))
async def buy(cb: CallbackQuery, bot: Bot):
    key = cb.data.split(":")[1]
    plan = config.PLANS.get(key)
    if not plan:
        return await cb.answer(tr("پلن نامعتبر", "Invalid plan"), show_alert=True)
    await bot.send_invoice(
        chat_id=cb.from_user.id,
        title=tr(plan["title"], plan["title_en"]),
        description=tr(f"دسترسی VIP ربات سیگنال به مدت {plan['days']} روز", f"VIP access to the signals bot for {plan['days']} days"),
        payload=f"vip:{key}",
        currency="XTR",                 # استارز
        provider_token="",              # برای استارز خالی می‌ماند
        prices=[LabeledPrice(label=tr(plan["title"], plan["title_en"]), amount=plan["stars"])],
    )
    await cb.answer()


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = q.invoice_payload.startswith("vip:") and \
        q.invoice_payload.split(":")[1] in config.PLANS
    await q.answer(ok=ok, error_message=None if ok else tr("پلن نامعتبر است", "Invalid plan"))


@router.message(F.successful_payment)
async def paid(m: Message, bot: Bot):
    sp = m.successful_payment
    key = sp.invoice_payload.split(":")[1]
    plan = config.PLANS[key]
    await db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.full_name)
    await db.add_payment(m.from_user.id, key, sp.total_amount, sp.telegram_payment_charge_id)
    until = await db.add_vip(m.from_user.id, plan["days"])
    await m.answer(page(head("🎉", tr("پرداخت موفق بود", "Payment successful"), tr("به باشگاه VIP خوش اومدی", "Welcome to the VIP club")),
                        card([tr(f"💎 VIP تا  <b>{ltr(f'{until:%Y-%m-%d}')}</b> فعاله",
                                 f"💎 VIP active until  <b>{ltr(f'{until:%Y-%m-%d}')}</b>")]),
                        tr("💎🦉 از این به بعد سیگنال‌های شکار جغد خودکار میاد پیوی‌ت.",
                           "💎🦉 From now on Owl Hunt signals arrive in your DM automatically.")),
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
    await m.answer(page(head("🛟", tr("پشتیبانی پرداخت", "Payment support")),
                        tr("اگه توی پرداخت یا فعال‌سازی VIP مشکلی داشتی، آیدی عددی خودت (از بخش «حساب من») "
                           "و زمان پرداخت رو برای ادمین بفرست.",
                           "If you have a problem with payment or VIP activation, send the admin your numeric ID "
                           "(from “My account”) and the payment time.")))


@router.message(Command("terms"))
async def terms(m: Message):
    await m.answer(page(head("📜", tr("قوانین", "Terms")), card([
        tr("• تحلیل‌ها و سیگنال‌ها خودکار و صرفاً آموزشی‌اند و توصیه مالی نیستند.",
           "• Analyses and signals are automated, for education only, and are not financial advice."),
        tr("• مسئولیت هر معامله و سود و زیان آن با خود کاربر است.",
           "• You are solely responsible for every trade and its profit or loss."),
        tr("• اشتراک VIP بعد از پرداخت بلافاصله فعال می‌شود.", "• VIP is activated immediately after payment."),
        tr("• در صورت مشکل فنی از طرف ربات، استارز از طریق /paysupport بازگردانده می‌شود.",
           "• If the bot has a technical fault, Stars are refunded via /paysupport.")])))
