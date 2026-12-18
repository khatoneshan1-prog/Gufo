"""متن‌های ثابت ربات (دوزبانه: فارسی/انگلیسی؛ زبان از i18n خوانده می‌شود)."""
import config
from i18n import tr
from ui import card, head, page


def welcome(name: str) -> str:
    return page(
        head("🦉", tr(f"{name} عزیز، به جغد تریدر خوش اومدی", f"Welcome to Owl Trader, {name}"),
             tr("تحلیل و سیگنال کریپتو و فارکس", "Crypto & forex analysis and signals")),
        card([tr("📊 تحلیل لحظه‌ای اسپات و فیوچرز", "📊 Live spot & futures analysis"),
              tr("🦉 شکار جغد: سیگنال خودکار", "🦉 Owl Hunt: automatic signals"),
              tr("📈 آمار و نتایج شفاف، برد و باخت", "📈 Transparent results, wins and losses"),
              tr("💱 فارکس و طلا (به‌زودی)", "💱 Forex & gold (coming soon)")]),
        tr("👇 از منوی زیر شروع کن", "👇 Start from the menu below"))


def lang_pick() -> str:
    return "🌐 زبان خود را انتخاب کنید · Choose your language"


def owl_intro(minutes: int, n: int, score: int) -> str:
    return page(
        head("💎🦉", tr("شکار جغد", "Owl Hunt"), tr("اسکنر خودکار بازار", "Automatic market scanner")),
        tr(f"جغد شب و روز بیداره 👀\nهر {minutes} دقیقه {n} ارز رو در اسپات و فیوچرز می‌گرده و فقط وقتی "
           f"فرصت <b>قوی</b> ببینه (امتیاز {score} به بالا) سیگنال می‌فرسته.",
           f"The owl never sleeps 👀\nEvery {minutes} min it scans {n} coins on spot and futures and "
           f"only sends a signal when it sees a <b>strong</b> setup (score {score}+)."),
        card([tr("🎯 نقطه‌ی ورود", "🎯 Entry"), tr("🛑 حد ضرر", "🛑 Stop loss"),
              tr("✅ سه تارگت", "✅ Three targets"), tr("⚙️ اهرم پیشنهادی", "⚙️ Suggested leverage")]),
        tr("🔔 بعدش خودش تارگت و استاپ رو پیگیری و خبر می‌ده.",
           "🔔 It then tracks targets and stop and notifies you."))


def owl_on(scan: str) -> str:
    return page(head("✅", tr("شکار جغد برای شما فعاله", "Owl Hunt is active for you")),
                tr(f"🕒 آخرین اسکن: {scan}", f"🕒 Last scan: {scan}"))


def owl_lock() -> str:
    return page(head("🔒", tr("ارسال خودکار فقط برای VIP", "Automatic delivery is VIP only")),
                tr("با VIP سیگنال‌ها خودشون میان پیوی‌ت، بدون اینکه چیزی رو از دست بدی.",
                   "With VIP, signals come straight to your DM so you never miss one."))


def method() -> str:
    return page(
        head("📚", tr("روش تحلیل", "Method"),
             tr("فقط قانون و محاسبه، نه حدس و نه هوش مصنوعی", "Pure rules and math: no guessing, no AI")),
        card([tr("📈 روند: EMA ۲۰ و ۵۰ و ۲۰۰", "📈 Trend: EMA 20 / 50 / 200"),
              tr("⚡️ مومنتوم: MACD", "⚡️ Momentum: MACD"),
              tr("🌡 قدرت بازار: RSI و ADX", "🌡 Strength: RSI and ADX"),
              tr("📊 حجم معاملات (کریپتو)", "📊 Volume (crypto)"),
              tr("🧱 حمایت و مقاومت از سقف و کف‌های اخیر", "🧱 Support/resistance from recent swings"),
              tr("🛑 حد ضرر بر اساس نوسان (ATR)", "🛑 Stop loss from volatility (ATR)")]),
        tr("هر سمت (خرید/فروش) از ۱۰۰ امتیاز می‌گیره؛ از ۷۰ به بالا و بعد از چند فیلتر "
           "(روند تایم‌فریم بالاتر، پولبک، نزدیک نبودن به حمایت/مقاومت) سیگنال صادر می‌شه.",
           "Each side (buy/sell) gets a score out of 100; from 70 up, and after several filters "
           "(higher-timeframe trend, pullback, room to support/resistance) a signal is issued."),
        tr("🎯 تارگت‌ها ۱R و ۲R و ۳R هستن (R = فاصله‌ی ورود تا استاپ) و بعد از تارگت ۱ استاپ میاد روی ورود.",
           "🎯 Targets are 1R, 2R and 3R (R = entry-to-stop distance); after target 1 the stop moves to entry."),
        tr("📈 نتیجه‌ی هر سیگنال، چه برد چه باخت، ثبت و شفاف نشون داده می‌شه.",
           "📈 Every result, win or loss, is recorded and shown transparently."),
        tr("⚠️ هیچ سیگنالی تضمینی نیست؛ بیشتر از ۱ تا ۲٪ سرمایه رو توی یه معامله ریسک نکن.",
           "⚠️ No signal is guaranteed; never risk more than 1-2% of your capital on one trade."))


def account_help() -> str:
    return page(
        head("ℹ️", tr("راهنما", "Help")),
        tr("بازار ← ارز ← تایم‌فریم؛ تحلیل همون لحظه میاد.",
           "Market → coin → timeframe; the analysis arrives instantly."),
        card([tr(f"👤 رایگان: {config.FREE_DAILY_LIMIT} تحلیل در روز (بدون ورود، استاپ و تارگت)",
                 f"👤 Free: {config.FREE_DAILY_LIMIT} analysis/day (without entry, stop and targets)"),
              tr("💎 VIP: تحلیل نامحدود + سیگنال کامل + شکار جغد",
                 "💎 VIP: unlimited analysis + full signals + Owl Hunt")]),
        tr("پرداخت: /paysupport · قوانین: /terms", "Payments: /paysupport · Terms: /terms"))


def vip_text() -> str:
    return page(
        head("💎", tr("اشتراک VIP", "VIP subscription"), tr("پرداخت امن با ⭐ استارز", "Secure payment with ⭐ Stars")),
        card([tr("✅ تحلیل نامحدود", "✅ Unlimited analysis"),
              tr("✅ ورود، استاپ و ۳ تارگت", "✅ Entry, stop and 3 targets"),
              tr("✅ 🦉 شکار جغد: سیگنال خودکار", "✅ 🦉 Owl Hunt: automatic signals"),
              tr("✅ خبر لحظه‌ای تارگت و استاپ", "✅ Instant target and stop alerts")]),
        tr("👇 یه پلن انتخاب کن", "👇 Pick a plan"))


def quota_over() -> str:
    return page(head("⛔️", tr("تحلیل رایگان امروزت تموم شد", "Your free analysis for today is used up")),
                tr("فردا یکی دیگه داری؛ یا با VIP نامحدود تحلیل بگیر 👇",
                   "You get another one tomorrow; or go VIP for unlimited analysis 👇"))


def forex_soon() -> str:
    return tr("💱 بخش فارکس و طلا به‌زودی فعال می‌شه. با ما بمون!",
              "💱 Forex & gold is coming soon. Stay tuned!")


def exch_pick(current: str | None = None) -> str:
    return page(
        head("🏦", tr("صرافی خودت رو انتخاب کن", "Choose your exchange"),
             tr("قیمت و تحلیل‌ها از دیتای همون صرافی می‌آد", "Prices and analysis use that exchange's data")),
        card([tr("🇮🇷 Toobit · LBank · BitUnix · WEEX: مناسب کاربران ایران",
                 "🇮🇷 Toobit · LBank · BitUnix · WEEX: suited to users in Iran"),
              tr("🌍 Binance: برای کاربران خارج از ایران", "🌍 Binance: for users outside Iran"),
              tr("ℹ️ BitUnix و WEEX فقط فیوچرز دارن", "ℹ️ BitUnix and WEEX are futures only")]),
        tr("📊 آمار هر صرافی جداگانه حساب می‌شه و قاطی نمی‌شه. بعداً از «حساب و راهنما» عوضش کن.",
           "📊 Stats are kept separately per exchange and never mixed. You can change it later under “Account & help”."),
        tr(f"الان: <b>{current}</b>", f"Current: <b>{current}</b>") if current else None)
