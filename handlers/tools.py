"""ابزارها: هشدار قیمت و ماشین‌حساب ریسک/حجم پوزیشن."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

import calc
import config
import db
import keyboards as K
import lang_mw
import ui
from i18n import tr
from data import market
from ui import card, head, ltr, page, price

router = Router()
PENDING: dict[int, dict] = {}          # گفتگوی در حال انجام هر کاربر

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬،", "01234567890123456789.,,")
def risk_steps():
    return [(tr("💰 سرمایه‌ی حسابت چقدره؟ (به USDT)", "💰 What is your account balance? (USDT)"),
             tr("مثلاً 1000", "e.g. 1000")),
            (tr("🎚 چند درصد سرمایه رو توی این معامله ریسک می‌کنی؟", "🎚 What % of your balance do you risk on this trade?"),
             tr("پیشنهاد: 1 تا 2", "Suggested: 1 to 2")),
            (tr("🎯 قیمت ورود؟", "🎯 Entry price?"), tr("مثلاً 3120", "e.g. 3120")),
            (tr("🛑 قیمت استاپ؟", "🛑 Stop price?"),
             tr("مثلاً 3178 (بالای ورود = شورت، پایین ورود = لانگ)", "e.g. 3178 (above entry = short, below = long)"))]


def num(text: str) -> float:
    t = text.strip().translate(_DIGITS).replace(",", "")
    v = float(t)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError
    return v


def risk_text(balance, risk_pct, entry, stop) -> str:
    r = calc.position(balance, risk_pct, entry, stop)
    side = "🟢 LONG" if r["side"] == "LONG" else "🔴 SHORT"
    sp, ra, nt = ltr(f"{r['stop_pct']:.2f}%"), ltr(f"{r['risk_amt']:.2f}"), ltr(f"{r['notional']:,.2f}")
    lv, ls, fe = ltr(f"{max(1.0, r['lev_needed']):.1f}x"), ltr(str(r["lev_safe"]) + "x"), ltr(f"{r['fees']:.2f}")
    rows = [tr(f"{side} · استاپ {sp} از ورود", f"{side} · stop {sp} from entry"),
            tr(f"💸 ضرر در صورت خوردن استاپ: <b>{ra} USDT</b>", f"💸 Loss if stopped out: <b>{ra} USDT</b>"),
            tr(f"📦 حجم پوزیشن: <b>{nt} USDT</b>", f"📦 Position size: <b>{nt} USDT</b>"),
            tr(f"🪙 مقدار: {price(r['qty'])}", f"🪙 Quantity: {price(r['qty'])}"),
            tr(f"⚙️ اهرم لازم: حداقل {lv}", f"⚙️ Leverage needed: at least {lv}"),
            tr(f"🛡 اهرم امن (استاپ قبل از لیکویید): حداکثر {ls}", f"🛡 Safe leverage (stop before liquidation): max {ls}"),
            tr(f"🧾 کارمزد رفت‌وبرگشت (تقریبی): {fe} USDT", f"🧾 Round-trip fees (approx.): {fe} USDT")]
    tg = [tr(f"✅ تارگت {k} ({ltr(f'+{k}R')}): {price(p)} → {ltr(f'+{g:.2f}')} USDT",
             f"✅ Target {k} ({ltr(f'+{k}R')}): {price(p)} → {ltr(f'+{g:.2f}')} USDT") for k, p, g in r["targets"]]
    warns = []
    if risk_pct > 3:
        warns.append(tr("⚠️ ریسک بیشتر از ۳٪ خیلی زیاده؛ چند استاپ پشت‌سرهم حساب رو آسیب جدی می‌زنه.",
                        "⚠️ Risking more than 3% is too much; a few stops in a row will seriously hurt the account."))
    if not r["fits"]:
        warns.append(tr("⚠️ برای این استاپ، اهرم لازم از اهرم امن بیشتره: ریسک رو کم کن یا استاپ رو دورتر بذار.",
                        "⚠️ For this stop the needed leverage exceeds the safe leverage: lower the risk or widen the stop."))
    return page(head("🧮", tr("ماشین‌حساب ریسک", "Risk calculator"),
                     tr(f"سرمایه {ltr(f'{balance:,.0f}')} USDT · ریسک {ltr(f'{risk_pct:g}%')}",
                        f"Balance {ltr(f'{balance:,.0f}')} USDT · risk {ltr(f'{risk_pct:g}%')}")),
                card(rows), tr("<b>🎯 سود در تارگت‌ها</b>\n", "<b>🎯 Profit at targets</b>\n") + "\n".join(tg), *warns,
                tr("<i>محاسبه‌ی تقریبی است؛ مقدار دقیق را در صرافی هم چک کن.</i>",
                   "<i>Approximate; double-check exact numbers on your exchange.</i>"))


def _pending(m: Message) -> bool:
    return bool(m.text) and m.from_user.id in PENDING


# ---------- منو ----------
@router.callback_query(F.data == "tools")
async def tools(cb: CallbackQuery):
    PENDING.pop(cb.from_user.id, None)
    await cb.message.edit_text(page(
        head("🧰", tr("ابزارهای تریدر", "Trader tools"),
             tr("بدون ادعای پیش‌بینی؛ فقط کمک به مدیریت معامله", "No predictions; just help managing your trades")),
        card([tr("🔔 هشدار قیمت: وقتی قیمت به عدد دلخواهت رسید خبر بده",
                 "🔔 Price alerts: get notified when price reaches your level"),
              tr("🧮 ماشین‌حساب ریسک: حجم پوزیشن و اهرم امن با یک استاپ",
                 "🧮 Risk calculator: position size and safe leverage from one stop")])), reply_markup=K.tools_menu())
    await cb.answer()


# ---------- ماشین‌حساب ----------
@router.callback_query(F.data == "risk")
async def risk_start(cb: CallbackQuery):
    PENDING[cb.from_user.id] = {"k": "risk", "vals": []}
    q, hint = risk_steps()[0]
    await cb.message.edit_text(page(head("🧮", tr("ماشین‌حساب ریسک", "Risk calculator"), tr("مرحله ۱ از ۴", "Step 1 of 4")), q, f"<i>{hint}</i>"),
                               reply_markup=K.back_tools())
    await cb.answer()


@router.message(Command("risk"))
async def risk_cmd(m: Message, command: CommandObject):
    try:
        b, r, e, s = (num(x) for x in (command.args or "").split())
        await m.answer(risk_text(b, r, e, s), reply_markup=K.back_tools("risk", tr("🔁 محاسبه‌ی جدید", "🔁 New calculation")))
    except (ValueError, TypeError):
        await m.answer(tr("فرمت: /risk سرمایه درصد_ریسک ورود استاپ\nمثال: <code>/risk 1000 1 3120 3178</code>",
                          "Format: /risk balance risk_pct entry stop\nExample: <code>/risk 1000 1 3120 3178</code>"))


# ---------- هشدار قیمت ----------
async def _alerts_view(uid: int):
    rows = await db.user_alerts(uid)
    vip = await db.is_vip(uid)
    limit = config.ALERTS_VIP if vip else config.ALERTS_FREE
    body = [head("🔔", tr("هشدار قیمت", "Price alerts"), tr(f"{len(rows)} از {limit} هشدار فعال", f"{len(rows)} of {limit} alerts active"))]
    if rows:
        body.append(card([f"{a['symbol']} {'≥' if a['direction'] == 'above' else '≤'} {price(a['target'])}"
                          for a in rows]))
    body.append(tr("✍️ یه پیام بفرست: <b>نماد قیمت</b>\nمثال: <code>BTC 98000</code>\n"
                   f"نمادها: {' · '.join(config.CRYPTO_COINS)}",
                   "✍️ Send a message: <b>symbol price</b>\nExample: <code>BTC 98000</code>\n"
                   f"Symbols: {' · '.join(config.CRYPTO_COINS)}"))
    if not vip:
        body.append(tr(f"💎 رایگان تا {config.ALERTS_FREE} هشدار؛ VIP تا {config.ALERTS_VIP} هشدار.", f"💎 Free: up to {config.ALERTS_FREE} alerts; VIP: up to {config.ALERTS_VIP}."))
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
    await cb.answer(tr("🗑 حذف شد", "🗑 Deleted"))


async def create_alert(uid: int, sym: str, target: float) -> str:
    sym = sym.upper().replace("/USDT", "").replace("USDT", "")
    if sym not in config.CRYPTO_COINS:
        raise ValueError(tr(f"نماد پشتیبانی نمی‌شه. یکی از: {', '.join(config.CRYPTO_COINS)}", f"Unsupported symbol. Use one of: {', '.join(config.CRYPTO_COINS)}"))
    if target <= 0:
        raise ValueError(tr("قیمت باید مثبت باشه", "Price must be positive"))
    vip = await db.is_vip(uid)
    limit = config.ALERTS_VIP if vip else config.ALERTS_FREE
    if len(await db.user_alerts(uid)) >= limit:
        raise ValueError(tr(f"به سقف {limit} هشدار رسیدی." + ("" if vip else " با VIP تا 25 هشدار داری."), f"You reached the limit of {limit} alerts." + ("" if vip else " VIP gives you up to 25.")))
    ex = await lang_mw.get_exch(uid)
    cur = await market.price("spot", sym, ex=ex)
    if cur == target:
        raise ValueError(tr("قیمت فعلی دقیقاً همینه!", "That is exactly the current price!"))
    direction = "above" if target > cur else "below"
    await db.add_alert(uid, sym, target, direction, ex)
    arrow = tr("بالا رفت به", "rises to") if direction == "above" else tr("پایین اومد به", "falls to")
    return page(head("✅", tr("هشدار ثبت شد", "Alert set"), f"{sym}/USDT · {config.EXCH_NAMES.get(ex, ex)}"),
                card([tr(f"💰 قیمت الان: {price(cur)}", f"💰 Price now: {price(cur)}"),
                      tr(f"🎯 وقتی {arrow} {price(target)} خبرت می‌کنم", f"🎯 I'll notify you when price {arrow} {price(target)}")]))


@router.message(Command("alert"))
async def alert_cmd(m: Message, command: CommandObject):
    try:
        sym, t = (command.args or "").split()
        await m.answer(await create_alert(m.from_user.id, sym, num(t)), reply_markup=K.back_tools("alerts", tr("🔔 هشدارها", "🔔 Alerts")))
    except ValueError as e:
        await m.answer(tr(f"❌ {e}\nمثال: <code>/alert BTC 98000</code>", f"❌ {e}\nExample: <code>/alert BTC 98000</code>") if str(e) else tr("فرمت: /alert BTC 98000", "Format: /alert BTC 98000"))


# ---------- دریافت پاسخ‌های متنی ----------
@router.message(F.text, _pending)
async def pending_text(m: Message):
    uid = m.from_user.id
    st = PENDING[uid]
    try:
        if st["k"] == "alert":
            parts = m.text.split()
            if len(parts) != 2:
                raise ValueError(tr("فرمت: نماد و قیمت. مثال: BTC 98000", "Format: symbol and price. Example: BTC 98000"))
            out = await create_alert(uid, parts[0], num(parts[1]))
            PENDING.pop(uid, None)
            return await m.answer(out, reply_markup=K.back_tools("alerts", tr("🔔 هشدارها", "🔔 Alerts")))
        # ماشین‌حساب
        try:
            v = num(m.text)
        except ValueError:
            raise ValueError(tr("فقط یه عدد بفرست (مثلاً 1000)", "Send just a number (e.g. 1000)"))
        st["vals"].append(v)
        if len(st["vals"]) < 4:
            q, hint = risk_steps()[len(st["vals"])]
            return await m.answer(page(head("🧮", tr("ماشین‌حساب ریسک", "Risk calculator"), tr(f"مرحله {len(st['vals']) + 1} از ۴", f"Step {len(st['vals']) + 1} of 4")),
                                       q, f"<i>{hint}</i>"), reply_markup=K.back_tools())
        PENDING.pop(uid, None)
        await m.answer(risk_text(*st["vals"]), reply_markup=K.back_tools("risk", tr("🔁 محاسبه‌ی جدید", "🔁 New calculation")))
    except ValueError as e:
        if st["k"] == "risk" and len(st["vals"]) == 4:
            PENDING.pop(uid, None)           # ورودی‌ها نامعتبر بود؛ از اول شروع کنه
        await m.answer(f"❌ {e}")
