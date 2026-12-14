from aiogram.types import InlineKeyboardButton as B
from aiogram.types import InlineKeyboardMarkup

import config


def kb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu(vip: bool):
    """۶ دکمه: شکار جغد، اسپات، فیوچرز، فارکس، VIP، حساب و راهنما."""
    return kb([
        [B(text="💎🦉 شکار جغد", callback_data="owl")],
        [B(text="🪙 اسپات", callback_data="m:spot"),
         B(text="⚡ فیوچرز", callback_data="m:futures")],
        [B(text="💱 فارکس و طلا", callback_data="m:forex")],
        [B(text="💎 تمدید VIP" if vip else "💎 خرید VIP", callback_data="vip"),
         B(text="👤 حساب و راهنما", callback_data="me")],
    ])


def owl_menu(vip: bool, admin: bool = False):
    if vip:
        rows = [
            [B(text="🔔 سیگنال‌های باز", callback_data="active"),
             B(text="📊 آمار و نتایج", callback_data="stats")],
            [B(text="🕘 تاریخچه", callback_data="hist"),
             B(text="📚 روش تحلیل", callback_data="method")],
        ]
    else:
        rows = [
            [B(text="💎 خرید VIP", callback_data="vip")],
            [B(text="📊 آمار و نتایج", callback_data="stats"),
             B(text="🕘 تاریخچه", callback_data="hist")],
            [B(text="📚 روش تحلیل", callback_data="method")],
        ]
    if admin:
        rows.append([B(text="👑 آمار دستی و اسکنر (ادمین)", callback_data="admstats")])
    rows.append([B(text="🔙 منوی اصلی", callback_data="home")])
    return kb(rows)


def back_owl():
    return kb([[B(text="🔙 شکار جغد", callback_data="owl"),
                B(text="🏠 منو", callback_data="home")]])


def symbols(market: str):
    items = config.FOREX_PAIRS if market == "forex" else config.CRYPTO_COINS
    rows, row = [], []
    for s in items:
        label = "🥇 طلا" if s == "XAU/USD" else s
        row.append(B(text=label, callback_data=f"s:{market}:{s}"))
        if len(row) == 3:
            rows.append(row); row = []
    if row:
        rows.append(row)
    rows.append([B(text="🔙 منوی اصلی", callback_data="home")])
    return kb(rows)


def timeframes(market: str, symbol: str):
    return kb([
        [B(text=tf, callback_data=f"a:{market}:{symbol}:{tf}") for tf in config.TIMEFRAMES],
        [B(text="🔙 برگشت", callback_data=f"m:{market}")],
    ])


def after_analysis(market: str, symbol: str, tf: str, upsell: bool = False):
    rows = [[B(text="🔄 به‌روزرسانی", callback_data=f"a:{market}:{symbol}:{tf}"),
             B(text="⏱ تایم‌فریم دیگر", callback_data=f"s:{market}:{symbol}")]]
    if upsell:
        rows.append([B(text="💎 دیدن ورود و تارگت‌ها با VIP", callback_data="vip")])
    rows.append([B(text="🏠 منوی اصلی", callback_data="home")])
    return kb(rows)


def plans():
    rows = [[B(text=f"{p['title']} — {p['stars']} ⭐", callback_data=f"buy:{k}")]
            for k, p in config.PLANS.items()]
    rows.append([B(text="🔙 منوی اصلی", callback_data="home")])
    return kb(rows)


def back_home():
    return kb([[B(text="🔙 منوی اصلی", callback_data="home")]])


def buy_vip():
    return kb([[B(text="💎 خرید VIP", callback_data="vip")],
               [B(text="🔙 منوی اصلی", callback_data="home")]])


def account(vip: bool):
    rows = []
    if not vip:
        rows.append([B(text="💎 خرید VIP", callback_data="vip")])
    rows.append([B(text="📚 روش تحلیل", callback_data="method"),
                 B(text="🏠 منو", callback_data="home")])
    return kb(rows)


def free_event(buy: bool):
    """زیر پیام خبر نتیجه‌ی سیگنال برای کاربر رایگان."""
    if buy:
        return kb([[B(text="💎 خرید VIP", callback_data="vip")]])
    return kb([[B(text="📊 آمار و نتایج", callback_data="stats")]])
