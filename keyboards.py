from aiogram.types import InlineKeyboardButton as B
from aiogram.types import InlineKeyboardMarkup

import config
from i18n import tr


def kb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _menu() -> str:
    return tr("🔙 منوی اصلی", "🔙 Main menu")


def lang_picker():
    return kb([[B(text="🇮🇷 فارسی", callback_data="lang:fa"),
                B(text="🇬🇧 English", callback_data="lang:en")]])


def exch_picker():
    names = config.EXCH_NAMES
    btns = [B(text=f"🏦 {names.get(e, e)}", callback_data=f"exch:{e}") for e in config.EXCHANGES]
    return kb([btns[i:i + 2] for i in range(0, len(btns), 2)])


def main_menu(vip: bool):
    return kb([
        [B(text=tr("💎🦉 شکار جغد", "💎🦉 Owl Hunt"), callback_data="owl")],
        [B(text=tr("🪙 اسپات", "🪙 Spot"), callback_data="m:spot"),
         B(text=tr("⚡ فیوچرز", "⚡ Futures"), callback_data="m:futures")],
        [B(text=tr("💱 فارکس و طلا", "💱 Forex & Gold"), callback_data="m:forex"),
         B(text=tr("🧰 ابزارها", "🧰 Tools"), callback_data="tools")],
        [B(text=(tr("💎 تمدید VIP", "💎 Renew VIP") if vip else tr("💎 خرید VIP", "💎 Get VIP")),
           callback_data="vip"),
         B(text=tr("👤 حساب و راهنما", "👤 Account & help"), callback_data="me")],
    ])


def owl_menu(vip: bool, admin: bool = False):
    stats = B(text=tr("📊 آمار و نتایج", "📊 Stats & results"), callback_data="stats")
    hist = B(text=tr("🕘 تاریخچه", "🕘 History"), callback_data="hist")
    method = B(text=tr("📚 روش تحلیل", "📚 Method"), callback_data="method")
    if vip:
        rows = [[B(text=tr("🔔 سیگنال‌های باز", "🔔 Open signals"), callback_data="active"), stats],
                [hist, method]]
    else:
        rows = [[B(text=tr("💎 خرید VIP", "💎 Get VIP"), callback_data="vip")], [stats, hist], [method]]
    if admin:
        rows.append([B(text="👑 آمار دستی و اسکنر (ادمین)", callback_data="admstats")])
    rows.append([B(text=_menu(), callback_data="home")])
    return kb(rows)


def back_owl():
    return kb([[B(text=tr("🔙 شکار جغد", "🔙 Owl Hunt"), callback_data="owl"),
                B(text=tr("🏠 منو", "🏠 Menu"), callback_data="home")]])


def symbols(market: str):
    items = config.FOREX_PAIRS if market == "forex" else config.CRYPTO_COINS
    rows, row = [], []
    for s in items:
        label = tr("🥇 طلا", "🥇 Gold") if s == "XAU/USD" else s
        row.append(B(text=label, callback_data=f"s:{market}:{s}"))
        if len(row) == 3:
            rows.append(row); row = []
    if row:
        rows.append(row)
    rows.append([B(text=_menu(), callback_data="home")])
    return kb(rows)


def timeframes(market: str, symbol: str):
    return kb([
        [B(text=tf, callback_data=f"a:{market}:{symbol}:{tf}") for tf in config.TIMEFRAMES],
        [B(text=tr("🔙 برگشت", "🔙 Back"), callback_data=f"m:{market}")],
    ])


def after_analysis(market: str, symbol: str, tf: str, upsell: bool = False):
    rows = [[B(text=tr("🔄 به‌روزرسانی", "🔄 Refresh"), callback_data=f"a:{market}:{symbol}:{tf}"),
             B(text=tr("⏱ تایم‌فریم دیگر", "⏱ Other timeframe"), callback_data=f"s:{market}:{symbol}")]]
    if upsell:
        rows.append([B(text=tr("💎 دیدن ورود و تارگت‌ها با VIP", "💎 See entry & targets with VIP"),
                       callback_data="vip")])
    rows.append([B(text=tr("🏠 منوی اصلی", "🏠 Main menu"), callback_data="home")])
    return kb(rows)


def plans():
    rows = [[B(text=f"{tr(p['title'], p['title_en'])} — {p['stars']} ⭐", callback_data=f"buy:{k}")]
            for k, p in config.PLANS.items()]
    rows.append([B(text=_menu(), callback_data="home")])
    return kb(rows)


def back_home():
    return kb([[B(text=_menu(), callback_data="home")]])


def buy_vip():
    return kb([[B(text=tr("💎 خرید VIP", "💎 Get VIP"), callback_data="vip")],
               [B(text=_menu(), callback_data="home")]])


def account(vip: bool):
    rows = []
    if not vip:
        rows.append([B(text=tr("💎 خرید VIP", "💎 Get VIP"), callback_data="vip")])
    rows.append([B(text=tr("🌐 زبان / Language", "🌐 Language / زبان"), callback_data="chlang"),
                 B(text=tr("🏦 صرافی", "🏦 Exchange"), callback_data="chexch")])
    rows.append([B(text=tr("📚 روش تحلیل", "📚 Method"), callback_data="method"),
                 B(text=tr("🏠 منو", "🏠 Menu"), callback_data="home")])
    return kb(rows)


def free_event(buy: bool):
    """زیر پیام خبر نتیجه‌ی سیگنال برای کاربر رایگان."""
    if buy:
        return kb([[B(text=tr("💎 خرید VIP", "💎 Get VIP"), callback_data="vip")]])
    return kb([[B(text=tr("📊 آمار و نتایج", "📊 Stats & results"), callback_data="stats")]])


def _tools_home():
    return [B(text=tr("🧰 ابزارها", "🧰 Tools"), callback_data="tools"),
            B(text=tr("🏠 منو", "🏠 Menu"), callback_data="home")]


def tools_menu():
    return kb([[B(text=tr("🔔 هشدار قیمت", "🔔 Price alerts"), callback_data="alerts")],
               [B(text=tr("🧮 ماشین‌حساب ریسک و حجم", "🧮 Risk & position calculator"), callback_data="risk")],
               [B(text=_menu(), callback_data="home")]])


def back_tools(again: str | None = None, label: str | None = None):
    label = label or tr("🔁 دوباره", "🔁 Again")
    if again:
        return kb([[B(text=label, callback_data=again)], _tools_home()])
    return kb([_tools_home()])


def alerts_menu(alerts):
    rows = [[B(text=f"🗑 {a['symbol']} {'≥' if a['direction'] == 'above' else '≤'} {a['target']:g}",
               callback_data=f"adel:{a['id']}")] for a in alerts]
    rows.append(_tools_home())
    return kb(rows)
