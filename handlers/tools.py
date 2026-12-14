"""ابزارها: هشدار قیمت و ماشین‌حساب ریسک/حجم پوزیشن."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

import calc
import config
import db
import keyboards as K
import ui
from data import market
from ui import card, head, ltr, page, price

router = Router()
PENDING: dict[int, dict] = {}          # گفتگوی در حال انجام هر کاربر

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬،", "01234567890123456789.,,")
RISK_STEPS = [("💰 سرمایه‌ی حسابت چقدره؟ (به USDT)", "مثلاً 1000"),
              ("🎚 چند درصد سرمایه رو توی این معامله ریسک می‌کنی؟", "پیشنهاد: 1 تا 2"),
              ("🎯 قیمت ورود؟", "مثلاً 3120"),
              ("🛑 قیمت استاپ؟", "مثلاً 3178 (بالای ورود = شورت، پایین ورود = لانگ)")]


def num(text: str) -> float:
    t = text.strip().translate(_DIGITS).replace(",", "")
    v = float(t)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError
    return v


def risk_text(balance, risk_pct, entry, stop) -> str:
    r = calc.position(balance, risk_pct, entry, stop)
    side = "🟢 LONG" if r["side"] == "LONG" else "🔴 SHORT"
    rows = [f"{side} · استاپ {ltr(f'{r['stop_pct']:.2f}%')} از ورود",
            f"💸 ضرر در صورت خوردن استاپ: <b>{ltr(f'{r['risk_amt']:.2f}')} USDT</b>",
            f"📦 حجم پوزیشن: <b>{ltr(f'{r['notional']:,.2f}')} USDT</b>",
            f"🪙 مقدار: {price(r['qty'])}",
            f"⚙️ اهرم لازم: حداقل {ltr(f'{max(1.0, r['lev_needed']):.1f}x')}",
            f"🛡 اهرم امن (استاپ قبل از لیکویید): حداکثر {ltr(str(r['lev_safe']) + 'x')}",
            f"🧾 کارمزد رفت‌وبرگشت (تقریبی): {ltr(f'{r['fees']:.2f}')} USDT"]
    tg = [f"✅ تارگت {k} ({ltr(f'+{k}R')}): {price(p)} → {ltr(f'+{g:.2f}')} USDT" for k, p, g in r["targets"]]
    warns = []
    if risk_pct > 3:
        warns.append("⚠️ ریسک بیشتر از ۳٪ خیلی زیاده؛ چند استاپ پشت‌سرهم حساب رو آسیب جدی می‌زنه.")
    if not r["fits"]:
        warns.append("⚠️ برای این استاپ، اهرم لازم از اهرم امن بیشتره: ریسک رو کم کن یا استاپ رو دورتر بذار.")
    return page(head("🧮", "ماشین‌حساب ریسک", f"سرمایه {ltr(f'{balance:,.0f}')} USDT · ریسک {ltr(f'{risk_pct:g}%')}"),
                card(rows), "<b>🎯 سود در تارگت‌ها</b>\n" + "\n".join(tg), *warns,
                "<i>محاسبه‌ی تقریبی است؛ مقدار دقیق را در صرافی هم چک کن.</i>")


def _pending(m: Message) -> bool:
    return bool(m.text) and m.from_user.id in PENDING


# ---------- منو ----------
@router.callback_query(F.data == "tools")
async def tools(cb: CallbackQuery):
    PENDING.pop(cb.from_user.id, None)
    await cb.message.edit_text(page(
        head("🧰", "ابزارهای تریدر", "بدون ادعای پیش‌بینی؛ فقط کمک به مدیریت معامله"),
        card(["🔔 هشدار قیمت: وقتی قیمت به عدد دلخواهت رسید خبر بده",
              "🧮 ماشین‌حساب ریسک: حجم پوزیشن و اهرم امن با یک استاپ"])), reply_markup=K.tools_menu())
    await cb.answer()


# ---------- ماشین‌حساب ----------
@router.callback_query(F.data == "risk")
async def risk_start(cb: CallbackQuery):
    PENDING[cb.from_user.id] = {"k": "risk", "vals": []}
    q, hint = RISK_STEPS[0]
    await cb.message.edit_text(page(head("🧮", "ماشین‌حساب ریسک", "مرحله ۱ از ۴"), q, f"<i>{hint}</i>"),
                               reply_markup=K.back_tools())
    await cb.answer()


@router.message(Command("risk"))
async def risk_cmd(m: Message, command: CommandObject):
    try:
        b, r, e, s = (num(x) for x in (command.args or "").split())
        await m.answer(risk_text(b, r, e, s), reply_markup=K.back_tools("risk", "🔁 محاسبه‌ی جدید"))
    except (ValueError, TypeError):
        await m.answer("فرمت: /risk سرمایه درصد_ریسک ورود استاپ\nمثال: <code>/risk 1000 1 3120 3178</code>")


# ---------- هشدار قیمت ----------
async def _alerts_view(uid: int):
    rows = await db.user_alerts(uid)
    vip = await db.is_vip(uid)
    limit = config.ALERTS_VIP if vip else config.ALERTS_FREE
    body = [head("🔔", "هشدار قیمت", f"{len(rows)} از {limit} هشدار فعال")]
    if rows:
        body.append(card([f"{a['symbol']} {'≥' if a['direction'] == 'above' else '≤'} {price(a['target'])}"
                          for a in rows]))
    body.append("✍️ یه پیام بفرست: <b>نماد قیمت</b>\nمثال: <code>BTC 98000</code>\n"
                f"نمادها: {' · '.join(config.CRYPTO_COINS)}")
    if not vip:
        body.append(f"💎 رایگان تا {config.ALERTS_FREE} هشدار؛ VIP تا {config.ALERTS_VIP} هشدار.")
    return page(*body), K.alerts_menu(rows)


@router.callback_query(F.data == "alerts")
async def alerts(cb: CallbackQuery):
    PENDING[cb.from_user.id] = {"k": "alert"}
    text, kb = await _alerts_view(cb.from_user.id)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("adel:"))
async def alert_del(cb: CallbackQuery):
    await db.delete_alert(cb.from_user.id, int(cb.data.split(":")[1]))
    text, kb = await _alerts_view(cb.from_user.id)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer("🗑 حذف شد")


async def create_alert(uid: int, sym: str, target: float) -> str:
    sym = sym.upper().replace("/USDT", "").replace("USDT", "")
    if sym not in config.CRYPTO_COINS:
        raise ValueError(f"نماد پشتیبانی نمی‌شه. یکی از: {', '.join(config.CRYPTO_COINS)}")
    if target <= 0:
        raise ValueError("قیمت باید مثبت باشه")
    vip = await db.is_vip(uid)
    limit = config.ALERTS_VIP if vip else config.ALERTS_FREE
    if len(await db.user_alerts(uid)) >= limit:
        raise ValueError(f"به سقف {limit} هشدار رسیدی." + ("" if vip else " با VIP تا 25 هشدار داری."))
    cur = await market.price("spot", sym)
    if cur == target:
        raise ValueError("قیمت فعلی دقیقاً همینه!")
    direction = "above" if target > cur else "below"
    await db.add_alert(uid, sym, target, direction)
    arrow = "بالا رفت به" if direction == "above" else "پایین اومد به"
    return page(head("✅", "هشدار ثبت شد", f"{sym}/USDT"),
                card([f"💰 قیمت الان: {price(cur)}",
                      f"🎯 وقتی {arrow} {price(target)} خبرت می‌کنم"]))


@router.message(Command("alert"))
async def alert_cmd(m: Message, command: CommandObject):
    try:
        sym, t = (command.args or "").split()
        await m.answer(await create_alert(m.from_user.id, sym, num(t)), reply_markup=K.back_tools("alerts", "🔔 هشدارها"))
    except ValueError as e:
        await m.answer(f"❌ {e}\nمثال: <code>/alert BTC 98000</code>" if str(e) else "فرمت: /alert BTC 98000")


# ---------- دریافت پاسخ‌های متنی ----------
@router.message(F.text, _pending)
async def pending_text(m: Message):
    uid = m.from_user.id
    st = PENDING[uid]
    try:
        if st["k"] == "alert":
            parts = m.text.split()
            if len(parts) != 2:
                raise ValueError("فرمت: نماد و قیمت. مثال: BTC 98000")
            out = await create_alert(uid, parts[0], num(parts[1]))
            PENDING.pop(uid, None)
            return await m.answer(out, reply_markup=K.back_tools("alerts", "🔔 هشدارها"))
        # ماشین‌حساب
        try:
            v = num(m.text)
        except ValueError:
            raise ValueError("فقط یه عدد بفرست (مثلاً 1000)")
        st["vals"].append(v)
        if len(st["vals"]) < 4:
            q, hint = RISK_STEPS[len(st["vals"])]
            return await m.answer(page(head("🧮", "ماشین‌حساب ریسک", f"مرحله {len(st['vals']) + 1} از ۴"),
                                       q, f"<i>{hint}</i>"), reply_markup=K.back_tools())
        PENDING.pop(uid, None)
        await m.answer(risk_text(*st["vals"]), reply_markup=K.back_tools("risk", "🔁 محاسبه‌ی جدید"))
    except ValueError as e:
        if st["k"] == "risk" and len(st["vals"]) == 4:
            PENDING.pop(uid, None)           # ورودی‌ها نامعتبر بود؛ از اول شروع کنه
        await m.answer(f"❌ {e}")
