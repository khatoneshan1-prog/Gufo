# ربات تحلیل و سیگنال (کریپتو + فارکس) — پولی با استارز

## ساختار
```
main.py            اجرای بات + اسکنر
config.py          تنظیمات (از Variables)
db.py              دیتابیس Postgres (Neon)
keyboards.py       دکمه‌ها
data/market.py     دیتای توبیت (اسپات/فیوچرز) و Twelve Data (فارکس/طلا)
strategy/          اندیکاتورها + منطق سیگنال
handlers/user.py   منو، تحلیل، سیگنال‌های فعال، آمار، حساب
handlers/payment.py  خرید VIP با استارز + /paysupport + /terms
handlers/admin.py  پنل ادمین
scanner.py         اسکن خودکار + پیگیری تارگت/استاپ + وین‌ریت
```

## راه‌اندازی روی Railway
1. پوشه را در یک ریپوی GitHub پوش کنید و در Railway از همان ریپو سرویس بسازید.
2. در Neon یک دیتابیس بسازید و Connection string را در `DATABASE_URL` بگذارید.
   اگر آخر لینک `&channel_binding=require` دارد، آن تکه را پاک کنید (asyncpg قبولش نمی‌کند).
3. Variables را مطابق `.env.example` پر کنید:
   - `BOT_TOKEN` از BotFather
   - `ADMIN_IDS` آیدی عددی شما (با کاما برای چند ادمین)
   - `TWELVEDATA_KEY` از twelvedata.com (پلن رایگان). بدون آن بخش فارکس خاموش می‌ماند.
   - `SIGNAL_CHANNEL_ID` (اختیاری) آیدی کانال VIP؛ بات باید ادمین کانال باشد.
4. Start command: `python main.py`

## نکته‌ها
- اگر در فیوچرز خطای «Invalid symbol» گرفتید، فرمت نماد را از مستندات توبیت (api-docs.toobit.com)
  چک کنید و `TOOBIT_FUTURES_FMT` را عوض کنید (پیش‌فرض: `{coin}-SWAP-USDT`).
- کاربر رایگان: روزانه `FREE_DAILY_LIMIT` تحلیل، بدون نمایش ورود/استاپ/تارگت.
- VIP: همه‌چیز + ارسال خودکار سیگنال‌ها و خبر تارگت/استاپ.
- اسکنر هر `SCAN_INTERVAL_MIN` دقیقه روی تایم‌فریم `SCAN_TIMEFRAME` اجرا می‌شود؛ فارکس هر ۴ دور
  (برای ماندن در سقف API رایگان Twelve Data).
- پیگیری تارگت/استاپ با قیمت لحظه‌ای هنگام هر دور انجام می‌شود، پس شدوهای کوتاه بین دو دور دیده نمی‌شوند.
- `MIN_SCORE` را بالا ببرید (مثلاً ۸۰) تا سیگنال کمتر ولی گزینشی‌تر شود.

## دستورات ادمین
`/admin` آمار و درآمد · `/givevip id days` · `/takevip id days` · `/refund id charge_id`
· `/broadcast` و `/broadcast_vip` (روی پیام ریپلای کنید) · `/scan` اسکن دستی

## قبل از فروش
چند هفته بات را روشن بگذارید و از بخش «آمار وین‌ریت» نتیجه واقعی را ببینید.
اگر وین‌ریت و نسبت سود به ضرر قابل قبول بود، فروش VIP را شروع کنید.
