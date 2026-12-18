"""بخش کاربر: منو، شکار جغد، تحلیل، آمار، حساب."""
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message

import config
import db
import keyboards as K
import scanner
import lang_mw
import texts
import reports
from data import market
from data.context import get_context
from strategy.results import group, merge, realized_r, result_label, risk_pct, rs_from_row
from strategy.signals import (MARKET_FA, SIDE_SHORT, age_text, analyze, format_analysis,
                              sig_from_row, stat_line, sum_line, sym_name)
from i18n import tr, use
from ui import card, head, ltr, page, price, r_str

router = Router()


async def edit(cb: CallbackQuery, text: str, markup=None):
    try:
        await cb.message.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            await cb.message.answer(text, reply_markup=markup)


@router.message(CommandStart())
async def start(m: Message):
    await db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.full_name)
    if not await lang_mw.get(m.from_user.id):          # کاربر تازه: اول زبان
        return await m.answer(texts.lang_pick(), reply_markup=K.lang_picker())
    vip = await db.is_vip(m.from_user.id)
    await m.answer(texts.welcome(m.from_user.first_name), reply_markup=K.main_menu(vip))


@router.callback_query(F.data.startswith("lang:"))
async def set_lang(cb: CallbackQuery):
    lang = cb.data.split(":")[1]
    if lang not in ("fa", "en"):
        return await cb.answer()
    await db.upsert_user(cb.from_user.id, cb.from_user.username, cb.from_user.full_name)
    await lang_mw.set_(cb.from_user.id, lang)
    use(lang)
    if not await lang_mw.has_exch(cb.from_user.id):      # اولین بار: صرافی هم انتخاب شود
        await edit(cb, texts.exch_pick(), K.exch_picker())
        return await cb.answer("✅")
    vip = await db.is_vip(cb.from_user.id)
    await edit(cb, texts.welcome(cb.from_user.first_name), K.main_menu(vip))
    await cb.answer("✅")


def exch_name(ex: str) -> str:
    return config.EXCH_NAMES.get(ex, ex)


async def _after_setup(cb: CallbackQuery):
    vip = await db.is_vip(cb.from_user.id)
    await edit(cb, texts.welcome(cb.from_user.first_name), K.main_menu(vip))


@router.callback_query(F.data.startswith("exch:"))
async def set_exch(cb: CallbackQuery):
    ex = cb.data.split(":")[1]
    if ex not in config.EXCHANGES:
        return await cb.answer()
    await db.upsert_user(cb.from_user.id, cb.from_user.username, cb.from_user.full_name)
    await lang_mw.set_exch(cb.from_user.id, ex)
    await _after_setup(cb)
    await cb.answer(tr(f"✅ صرافی: {exch_name(ex)}", f"✅ Exchange: {exch_name(ex)}"))


@router.callback_query(F.data == "chexch")
async def chexch(cb: CallbackQuery):
    await edit(cb, texts.exch_pick(exch_name(await lang_mw.get_exch(cb.from_user.id))), K.exch_picker())
    await cb.answer()


@router.callback_query(F.data == "chlang")
async def chlang(cb: CallbackQuery):
    await edit(cb, texts.lang_pick(), K.lang_picker())
    await cb.answer()


@router.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer(texts.account_help())


@router.callback_query(F.data == "home")
async def home(cb: CallbackQuery):
    vip = await db.is_vip(cb.from_user.id)
    await edit(cb, texts.welcome(cb.from_user.first_name), K.main_menu(vip))
    await cb.answer()


# ---------- شکار جغد ----------
@router.callback_query(F.data == "owl")
async def owl(cb: CallbackQuery):
    vip = await db.is_vip(cb.from_user.id)
    text = texts.owl_intro(config.SCAN_INTERVAL_MIN, len(config.CRYPTO_COINS), config.MIN_SCORE)
    if vip:
        last = scanner.STATE["last_scan"]
        scan = age_text(last) if last else tr("هنوز اسکنی انجام نشده (بعد از روشن شدن ربات)",
                                              "No scan yet (after the bot starts)")
        text += "\n\n" + texts.owl_on(scan)
    else:
        text += "\n\n" + texts.owl_lock()
        total = merge((await db.stats(30, await lang_mw.get_exch(cb.from_user.id))).values())
        if total["total"]:
            text += "\n\n" + page(tr("📊 <b>نتیجه ۳۰ روز اخیر</b>\n", "📊 <b>Last 30 days</b>\n") + sum_line(total))
    await edit(cb, text, K.owl_menu(vip, cb.from_user.id in config.ADMIN_IDS))
    await cb.answer()


@router.callback_query(F.data == "active")
async def active(cb: CallbackQuery):
    if not await db.is_vip(cb.from_user.id):
        await edit(cb, texts.owl_lock(), K.buy_vip())
        return await cb.answer()
    rows = await db.open_signals(await lang_mw.get_exch(cb.from_user.id))
    if not rows:
        await edit(cb, page(head("🔔", tr("سیگنال باز نداریم", "No open signals")), tr("جغد داره می‌پاد 🦉", "The owl is watching 🦉")), K.back_owl())
        return await cb.answer()
    blocks = [head("🔔", tr(f"سیگنال‌های باز ({len(rows)})", f"Open signals ({len(rows)})"))]
    for r in rows[:8]:
        blocks.append(card([
            f"<b>#{r['id']} {sym_name(r['market'], r['symbol'])}</b> · {SIDE_SHORT[r['side']]}",
            f"{MARKET_FA[r['market']]} · {r['tf']} · {age_text(r['created'])}",
            f"🎯 {price(r['entry'])}   🛑 {price(r['sl'])} ({ltr(f'-{risk_pct(r):.2f}%')})",
            f"✅ {price(r['tp1'])} · {price(r['tp2'])} · {price(r['tp3'])}",
            tr(f"📍 تارگت‌های خورده: {r['hit_tp']} از ۳", f"📍 Targets hit: {r['hit_tp']} of 3")]))
    await edit(cb, page(*blocks), K.back_owl())
    await cb.answer()


@router.callback_query(F.data == "stats")
async def stats(cb: CallbackQuery):
    ex = await lang_mw.get_exch(cb.from_user.id)
    rows = await db.closed_rows(30, ver=config.STRATEGY_VER, exch=ex)
    if not rows:
        await edit(cb, page(head("📊", tr("آمار و نتایج", "Stats & results")),
                            tr("هنوز سیگنال بسته‌شده‌ای نداریم. نتایج به‌محض بسته شدن اینجا میاد، چه برد چه باخت.",
                               "No closed signals yet. Results appear here as soon as they close, wins and losses alike.")),
                   K.back_owl())
        return await cb.answer()
    by_m = group(rows, lambda r: r["market"])
    by_s = group(rows, lambda r: (r["market"], r["symbol"]))
    mk_rows = [f"<b>{MARKET_FA[mk]}</b>\n{sum_line(by_m[mk])}" for mk in ("spot", "futures", "forex")
               if mk in by_m]
    total = merge(by_m.values())
    top = sorted(by_s.items(), key=lambda kv: (-kv[1]["total"], -kv[1]["r"]))[:8]
    coins = [f"▫️ {sym_name(mk, sym)}: {sum_line(x)}" for (mk, sym), x in top]
    await edit(cb, page(head("📊", tr("آمار و نتایج", "Stats & results"),
                             tr(f"{exch_name(ex)} · ۳۰ روز اخیر · همه‌ی سیگنال‌ها، برد و باخت",
                                f"{exch_name(ex)} · last 30 days · all signals, wins and losses")),
                        card(mk_rows + [tr(f"🧮 <b>جمع کل</b>\n{sum_line(total)}", f"🧮 <b>Total</b>\n{sum_line(total)}")]),
                        tr("<b>🪙 به تفکیک ارز</b>\n", "<b>🪙 By coin</b>\n") + "\n".join(coins),
                        tr("<i>ℹ️ برد = حداقل تارگت ۱ · R: ریسک هر سیگنال = ۱R\n"
                              "برایند = جمع سود و زیان همه‌ی سیگنال‌ها بر حسب درصد حرکت قیمت (بدون اهرم)؛ "
                              "میانگین = متوسط هر سیگنال</i>",
                              "<i>ℹ️ Win = at least target 1 · R: risk per signal = 1R\n"
                              "Net = sum of all signals' profit/loss in % price move (unleveraged); "
                              "avg = per-signal average</i>")), K.back_owl())
    await cb.answer()


@router.callback_query(F.data == "hist")
async def hist(cb: CallbackQuery):
    rows = await db.recent_closed(10, await lang_mw.get_exch(cb.from_user.id))
    if not rows:
        await edit(cb, page(head("🕘", tr("تاریخچه", "History")), tr("هنوز سیگنال بسته‌شده‌ای نداریم.", "No closed signals yet.")), K.back_owl())
        return await cb.answer()
    admin = cb.from_user.id in config.ADMIN_IDS
    items = []
    for r in rows:
        icon, label = result_label(r["status"], r["hit_tp"])
        rr = realized_r(r["status"], r["hit_tp"], rs_from_row(r))
        line = (f"{icon} <b>#{r['id']} {sym_name(r['market'], r['symbol'])}</b> · "
                f"{r['side']} · {label} · <b>{r_str(rr)}</b> · <b>{ltr(f'{rr * risk_pct(r):+.2f}%')}</b>")
        if admin and r["exit_price"]:
            line += f"\n    {price(r['entry'])} ← {price(r['exit_price'])}"
        items.append(line)
    await edit(cb, page(head("🕘", tr("۱۰ سیگنال اخیر", "Last 10 signals")), "\n\n".join(items)), K.back_owl())
    await cb.answer()


@router.callback_query(F.data == "admstats")
async def admstats(cb: CallbackQuery):
    if cb.from_user.id not in config.ADMIN_IDS:
        return await cb.answer("فقط ادمین", show_alert=True)
    await edit(cb, await reports.admin_breakdown(), K.back_owl())
    await cb.answer()


@router.callback_query(F.data == "method")
async def method(cb: CallbackQuery):
    await edit(cb, texts.method(), K.back_owl())
    await cb.answer()


# ---------- حساب و راهنما ----------
@router.callback_query(F.data.in_({"me", "help"}))
async def me(cb: CallbackQuery):
    u = await db.get_user(cb.from_user.id)
    vip = await db.is_vip(cb.from_user.id)
    if u and u["vip_until"] and u["vip_until"] > db.now():
        status = tr(f"💎 VIP تا {u['vip_until'].astimezone(config.TZ):%Y-%m-%d}",
                    f"💎 VIP until {u['vip_until'].astimezone(config.TZ):%Y-%m-%d}")
    elif vip:
        status = tr("👑 ادمین", "👑 Admin")
    else:
        left = await db.free_left(cb.from_user.id)
        status = tr(f"👤 رایگان (تحلیل امروز: {left})", f"👤 Free (analyses today: {left})")
    await edit(cb, page(head("👤", tr("حساب من", "My account")),
                        card([tr(f"🆔 آیدی: <code>{cb.from_user.id}</code>", f"🆔 ID: <code>{cb.from_user.id}</code>"),
                              tr(f"وضعیت: {status}", f"Status: {status}"),
                              tr(f"🏦 صرافی: {exch_name(await lang_mw.get_exch(cb.from_user.id))}",
                                 f"🏦 Exchange: {exch_name(await lang_mw.get_exch(cb.from_user.id))}")]),
                        texts.account_help()), K.account(vip))
    await cb.answer()


# ---------- انتخاب بازار / نماد / تایم‌فریم ----------
@router.callback_query(F.data.startswith("m:"))
async def pick_market(cb: CallbackQuery):
    mk = cb.data.split(":")[1]
    if mk == "forex" and not config.TWELVEDATA_KEY:
        await cb.answer(texts.forex_soon(), show_alert=True)
        return
    ex = await lang_mw.get_exch(cb.from_user.id)
    if mk != "forex" and mk not in config.EXCH_MARKETS.get(ex, ("spot", "futures")):
        await cb.answer(tr(f"{exch_name(ex)} بازار {MARKET_FA[mk]} نداره؛ از «حساب و راهنما» صرافی رو عوض کن.",
                           f"{exch_name(ex)} has no {MARKET_FA[mk]} market; change exchange under “Account & help”."),
                        show_alert=True)
        return
    await edit(cb, page(head("🪙", MARKET_FA[mk], tr("یک نماد انتخاب کن", "Pick a symbol"))), K.symbols(mk))
    await cb.answer()


@router.callback_query(F.data.startswith("s:"))
async def pick_symbol(cb: CallbackQuery):
    _, mk, sym = cb.data.split(":", 2)
    await edit(cb, page(head("⏱", f"{sym} · {MARKET_FA[mk]}", tr("تایم‌فریم رو انتخاب کن", "Pick a timeframe"))), K.timeframes(mk, sym))
    await cb.answer()


@router.callback_query(F.data.startswith("a:"))
async def do_analysis(cb: CallbackQuery):
    _, mk, sym, tf = cb.data.split(":", 3)
    uid = cb.from_user.id
    vip = await db.is_vip(uid)
    ex = await lang_mw.get_exch(uid)
    left = None
    if not vip:
        left = await db.free_left(uid)
        if left <= 0:
            await edit(cb, texts.quota_over(), K.buy_vip())
            return await cb.answer()
    await cb.answer(tr("⏳ در حال تحلیل...", "⏳ Analyzing..."))
    try:
        candles = await market.klines(mk, sym, tf, 300, ex=ex)
        ctx = await get_context(mk, sym, tf, ex)
        an = analyze(candles, mk, sym, tf, config.MIN_SCORE, htf=ctx["htf"], regime=ctx["regime"])
    except Exception as e:  # noqa: BLE001
        await edit(cb, page(head("❌", tr("گرفتن داده ناموفق بود", "Failed to fetch data"), tr("کمی بعد دوباره امتحان کن", "Try again in a moment")),
                            f"<code>{e}</code>"), K.timeframes(mk, sym))
        return                                # سهمیه‌ی رایگان مصرف نمی‌شود
    if not vip:
        await db.use_free_quota(uid)
        left -= 1

    sid = age = None
    if an.signal:
        # اگر همین سیگنال از قبل باز است، همان مقادیر ثبت‌شده نشان داده می‌شود
        row = await db.find_open(mk, sym, tf, an.signal["side"], ex)
        if row:
            sid = row["id"]
            an.signal = sig_from_row(row)
            age = age_text(row["created"])
        else:
            sid = await db.add_signal(mk, sym, tf, an.signal, broadcast=False, src="manual", exch=ex)
        await db.add_view(uid, sid)           # برای خبر دادن نتیجه‌ی بعدی

    text = format_analysis(an, locked=not vip,
                           stat_line=stat_line(await db.stats(30, ex), mk), sid=sid, age=age,
                           exch=None if mk == "forex" else exch_name(ex))
    if not vip:
        text += "\n\n" + (tr(f"🎟 تحلیل رایگان باقی‌مانده‌ی امروز: {ltr(str(left))}",
                              f"🎟 Free analyses left today: {ltr(str(left))}") if left
                         else tr("🎟 تحلیل رایگان امروز تموم شد · VIP = نامحدود",
                                 "🎟 Free analyses used up today · VIP = unlimited"))
    await edit(cb, text, K.after_analysis(mk, sym, tf, upsell=bool(an.signal) and not vip))
