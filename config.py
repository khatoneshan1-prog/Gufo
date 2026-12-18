"""تنظیمات بات — همه از متغیرهای محیطی (Railway → Variables) خوانده می‌شود."""
import os
from datetime import timedelta, timezone


def _ids(raw: str) -> set[int]:
    return {int(x) for x in raw.replace(" ", "").split(",") if x}


# ساعت تهران (بدون ساعت تابستانی)
TZ = timezone(timedelta(hours=3, minutes=30))

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = _ids(os.getenv("ADMIN_IDS", ""))
DATABASE_URL = os.getenv("DATABASE_URL", "")          # Neon Postgres
TWELVEDATA_KEY = os.getenv("TWELVEDATA_KEY", "")      # برای فارکس (رایگان از twelvedata.com)
SIGNAL_CHANNEL_ID = os.getenv("SIGNAL_CHANNEL_ID", "")  # اختیاری: کانال VIP برای ارسال سیگنال

# ---- قیمت اشتراک‌ها به استارز (XTR) ----
PLANS = {
    "week":  {"title": "VIP یک هفته", "title_en": "VIP 1 week",  "days": 7,  "stars": int(os.getenv("PRICE_WEEK", "150"))},
    "month": {"title": "VIP یک ماه", "title_en": "VIP 1 month",   "days": 30, "stars": int(os.getenv("PRICE_MONTH", "500"))},
    "season": {"title": "VIP سه ماه", "title_en": "VIP 3 months",  "days": 90, "stars": int(os.getenv("PRICE_SEASON", "1200"))},
}

# تعداد تحلیل رایگان در روز برای کاربر عادی
FREE_DAILY_LIMIT = int(os.getenv("FREE_DAILY_LIMIT", "1"))

# ---- لیست بازارها ----
CRYPTO_COINS = os.getenv(
    "CRYPTO_COINS", "BTC,ETH,SOL,BNB,XRP,DOGE,TON,ADA,AVAX,LINK"
).split(",")
FOREX_PAIRS = os.getenv(
    "FOREX_PAIRS", "EUR/USD,GBP/USD,USD/JPY,AUD/USD,USD/CAD,USD/CHF,XAU/USD"
).split(",")

TIMEFRAMES = ["15m", "1h", "4h", "1d"]
SCAN_TIMEFRAME = os.getenv("SCAN_TIMEFRAME", "1h")      # تایم‌فریم اسکنر خودکار
SCAN_INTERVAL_MIN = int(os.getenv("SCAN_INTERVAL_MIN", "15"))
MIN_SCORE = int(os.getenv("MIN_SCORE", "70"))            # حداقل امتیاز برای ارسال خودکار سیگنال

# نسخه‌ی استراتژی؛ آمار عمومی فقط سیگنال‌های نسخه‌ی فعلی را نشان می‌دهد (قدیمی‌ها در دیتابیس می‌مانند)
STRATEGY_VER = 2
# ۱ = اسکنر فقط ثبت و پیگیری می‌کند و به VIPها نمی‌فرستد (حالت آزمایشی)
SCANNER_PAPER = os.getenv("SCANNER_PAPER", "0") == "1"
COOLDOWN_H = int(os.getenv("COOLDOWN_H", "12"))          # توقف روی یک ارز بعد از خوردن استاپ
MAX_SAME_DIR = int(os.getenv("MAX_SAME_DIR", "3"))       # سقف سیگنال باز هم‌جهت (کنترل همبستگی)
BREAKER_N = int(os.getenv("BREAKER_N", "6"))             # قطع‌کن: روی N سیگنال بسته‌ی اخیر
BREAKER_R = float(os.getenv("BREAKER_R", "-3"))          # اگر مجموع R کمتر/مساوی این شد، ارسال به VIP قطع می‌شود
BT_FEE = float(os.getenv("BT_FEE", "0.0006"))            # کارمزد فرضی هر طرف در بک‌تست

# ساعت (به وقت تهران) بکاپ شبانه و گزارش روزانه برای ادمین‌ها
BACKUP_HOUR = int(os.getenv("BACKUP_HOUR", "2"))
REPORT_HOUR = int(os.getenv("REPORT_HOUR", "8"))

# فرمت نماد فیوچرز توبیت (مثال: BTC-SWAP-USDT)
TOOBIT_FUTURES_FMT = os.getenv("TOOBIT_FUTURES_FMT", "{coin}-SWAP-USDT")

# ---- صرافی‌های منبع داده (کاربر یکی را انتخاب می‌کند؛ آمار هر صرافی جدا نگه داشته می‌شود) ----
EXCHANGES = [e.strip() for e in os.getenv("EXCHANGES", "toobit,binance,lbank,bitunix,weex").split(",") if e.strip()]
EXCH_NAMES = {"toobit": "Toobit", "binance": "Binance", "lbank": "LBank", "bitunix": "BitUnix", "weex": "WEEX"}
EXCH_MARKETS = {"bitunix": ("futures",), "weex": ("futures",)}      # بقیه: اسپات و فیوچرز
DEFAULT_EXCH = "toobit"
BINANCE_SPOT_URL = os.getenv("BINANCE_SPOT_URL", "https://data-api.binance.vision")
BINANCE_FUT_URL = os.getenv("BINANCE_FUT_URL", "https://fapi.binance.com")

# v3: ترند لاین + روند تایم‌فریم بالاتر؛ فقط آزمایشی (ثبت و پیگیری، بدون ارسال به VIPها)
V3_PAPER = os.getenv("V3_PAPER", "1") == "1"
ALERTS_FREE = int(os.getenv("ALERTS_FREE", "2"))
ALERTS_VIP = int(os.getenv("ALERTS_VIP", "25"))
