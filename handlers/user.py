"""بخش کاربر: منو، تحلیل، سیگنال‌های فعال، آمار، حساب."""
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message

import config
import db
import keyboards as K
from data import market
from strategy.signals import MARKET_FA, analyze, fmt, format_analysis

router = Router()

WELCOME = (
    "سلام {name} 👋\n\n"
    "به ربات <b>تحلیل و سیگنال</b> خوش اومدی.\n"
    "🪙 کریپتو (اسپات و فیوچرز، دیتای صرافی توبیت)\n"
    "💱 فارکس و طلا\n\n"
    "یه بازار انتخاب کن 👇"
)

HELP = (
    "ℹ️ <b>راهنما</b>\n\n"
    "۱. بازار (اسپات، فیوچرز یا فارکس) را انتخاب کنید.\n"
    "۲. ارز یا جفت‌ارز و بعد تایم‌فریم را بزنید.\n"
    "۳. ربات روند، RSI، MACD، حمایت/مقاومت را حساب می‌کند و اگر شرایط مناسب باشد "
    "نقطه ورود، حد ضرر و ۳ تارگت می‌دهد.\n\n"
    f"👤 کاربر رایگان: {config.FREE_DAILY_LIMIT} تحلیل در روز، بدون نمایش نقطه ورود.\n"
    "💎 VIP: تحلیل نامحدود + نقطه ورود/استاپ/تارگت + ارسال خودکار سیگنال‌های جدید.\n\n"
    "⚠️ هیچ سیگنالی تضمینی نیست. همیشه حد ضرر بگذارید و بیش از ۱ تا ۲٪ سرمایه را "
    "در یک معامله ریسک نکنید.\n\n"
    "پشتیبانی پرداخت: /paysupport\nقوانین: /terms"
)


async def edit(cb: CallbackQuery, text: str, markup=None):
    try:
        await cb.message.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            await cb.message.answer(text, reply_markup=markup)


@router.message(CommandStart())
async def start(m: Message):
    await db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.full_name)
    vip = await db.is_vip(m.from_user.id)
    await m.answer(WELCOME.format(name=m.from_user.first_name), reply_markup=K.main_menu(vip))


@router.callback_query(F.data == "home")
async def home(cb: CallbackQuery):
    vip = await db.is_vip(cb.from_user.id)
    await edit(cb, WELCOME.format(name=cb.from_user.first_name), K.main_menu(vip))
    await cb.answer()


@router.callback_query(F.data == "help")
async def help_(cb: CallbackQuery):
    await edit(cb, HELP, K.back_home())
    await cb.answer()


@router.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer(HELP)


# ---------- انتخاب بازار / نماد / تایم‌فریم ----------
@router.callback_query(F.data.startswith("m:"))
async def pick_market(cb: CallbackQuery):
    mk = cb.data.split(":")[1]
    if mk == "forex" and not config.TWELVEDATA_KEY:
        await cb.answer("بخش فارکس هنوز فعال نشده.", show_alert=True)
        return
    await edit(cb, f"<b>{MARKET_FA[mk]}</b> — یک نماد انتخاب کنید:", K.symbols(mk))
    await cb.answer()


@router.callback_query(F.data.startswith("s:"))
async def pick_symbol(cb: CallbackQuery):
    _, mk, sym = cb.data.split(":", 2)
    await edit(cb, f"<b>{sym}</b> | {MARKET_FA[mk]}\nتایم‌فریم را انتخاب کنید:",
               K.timeframes(mk, sym))
    await cb.answer()


@router.callback_query(F.data.startswith("a:"))
async def do_analysis(cb: CallbackQuery):
    _, mk, sym, tf = cb.data.split(":", 3)
    uid = cb.from_user.id
    vip = await db.is_vip(uid)
    left = None
    if not vip:
        left = await db.use_free_quota(uid)
        if left is None:
            await edit(cb, "⛔️ سهمیه تحلیل رایگان امروز تمام شد.\n"
                           "با VIP تحلیل نامحدود و سیگنال کامل بگیرید 👇", K.buy_vip())
            await cb.answer()
            return
    await cb.answer("⏳ در حال تحلیل...")
    try:
        candles = await market.klines(mk, sym, tf, 300)
        an = analyze(candles, mk, sym, tf, config.MIN_SCORE)
    except Exception as e:  # noqa: BLE001
        await edit(cb, f"❌ گرفتن داده ناموفق بود، کمی بعد دوباره امتحان کنید.\n<code>{e}</code>",
                   K.timeframes(mk, sym))
        return

    if vip:
        text = format_analysis(an)
    else:
        sig = an.signal
        an.signal = None
        text = format_analysis(an)
        if sig:
            side = "خرید 🟢" if sig["side"] == "LONG" else "فروش 🔴"
            text = text.replace(
                "⏸ <b>فعلاً سیگنال ورود نیست</b> — شرایط به حد نصاب نرسیده. صبر بهترین پوزیشن است.",
                f"🚨 <b>سیگنال {side} فعال است!</b>\n"
                "🔒 نقطه ورود، حد ضرر و تارگت‌ها فقط برای VIP نمایش داده می‌شود.")
        text += f"\n\n🎟 تحلیل رایگان باقی‌مانده امروز: {left}"
    await edit(cb, text, K.after_analysis(mk, sym, tf))


# ---------- سیگنال‌های فعال ----------
@router.callback_query(F.data == "active")
async def active(cb: CallbackQuery):
    rows = await db.open_signals()
    if not rows:
        await edit(cb, "فعلاً سیگنال باز نداریم. اسکنر هر چند دقیقه بازار را بررسی می‌کند.",
                   K.back_home())
        return await cb.answer()
    vip = await db.is_vip(cb.from_user.id)
    lines = [f"🔔 <b>سیگنال‌های باز ({len(rows)})</b>\n"]
    for r in rows[:15]:
        side = "🟢 LONG" if r["side"] == "LONG" else "🔴 SHORT"
        name = r["symbol"] if r["market"] == "forex" else f"{r['symbol']}/USDT"
        head = f"#{r['id']} {name} | {MARKET_FA[r['market']]} | {side} | {r['tf']}"
        if vip:
            lines.append(f"{head}\n   ورود {fmt(r['entry'])} | استاپ {fmt(r['sl'])} | "
                         f"TP {fmt(r['tp1'])} / {fmt(r['tp2'])} / {fmt(r['tp3'])} | "
                         f"تارگت خورده: {r['hit_tp']}")
        else:
            lines.append(f"{head}\n   🔒 جزئیات برای VIP")
    await edit(cb, "\n".join(lines), K.back_home() if vip else K.buy_vip())
    await cb.answer()


# ---------- آمار ----------
@router.callback_query(F.data == "stats")
async def stats(cb: CallbackQuery):
    data = await db.stats(30)
    if not data:
        await edit(cb, "📊 هنوز سیگنال بسته‌شده‌ای برای آمار نداریم.", K.back_home())
        return await cb.answer()
    lines = ["📊 <b>آمار ۳۰ روز اخیر</b>\n(برد = حداقل تارگت ۱ خورده)\n"]
    for mk, s in data.items():
        if not s["total"]:
            continue
        wr = s["win"] / s["total"] * 100
        lines.append(f"<b>{MARKET_FA[mk]}</b>: {s['total']} سیگنال | "
                     f"وین‌ریت {wr:.0f}% | تارگت ۳: {s['tp3']} | استاپ: {s['loss']}")
    await edit(cb, "\n".join(lines), K.back_home())
    await cb.answer()


# ---------- حساب ----------
@router.callback_query(F.data == "me")
async def me(cb: CallbackQuery):
    u = await db.get_user(cb.from_user.id)
    vip = await db.is_vip(cb.from_user.id)
    if vip and u and u["vip_until"]:
        status = f"💎 VIP تا {u['vip_until']:%Y-%m-%d %H:%M} (UTC)"
    elif vip:
        status = "👑 ادمین"
    else:
        status = "👤 کاربر رایگان"
    await edit(cb, f"👤 <b>حساب من</b>\n\nآیدی: <code>{cb.from_user.id}</code>\nوضعیت: {status}",
               K.back_home() if vip else K.buy_vip())
    await cb.answer()
