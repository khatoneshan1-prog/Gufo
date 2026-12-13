from aiogram.types import InlineKeyboardButton as B
from aiogram.types import InlineKeyboardMarkup

import config


def kb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu(vip: bool):
    return kb([
        [B(text="🪙 کریپتو اسپات", callback_data="m:spot"),
         B(text="⚡ کریپتو فیوچرز", callback_data="m:futures")],
        [B(text="💱 فارکس و طلا", callback_data="m:forex")],
        [B(text="🔔 سیگنال‌های فعال", callback_data="active"),
         B(text="📊 آمار وین‌ریت", callback_data="stats")],
        [B(text="💎 VIP فعال است" if vip else "💎 خرید اشتراک VIP", callback_data="vip")],
        [B(text="👤 حساب من", callback_data="me"),
         B(text="ℹ️ راهنما", callback_data="help")],
    ])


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


def after_analysis(market: str, symbol: str, tf: str):
    return kb([
        [B(text="🔄 به‌روزرسانی", callback_data=f"a:{market}:{symbol}:{tf}"),
         B(text="⏱ تایم‌فریم دیگر", callback_data=f"s:{market}:{symbol}")],
        [B(text="🔙 منوی اصلی", callback_data="home")],
    ])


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
