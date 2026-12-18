"""دیتابیس Postgres (Neon) با asyncpg. همه‌ی جدول‌ها پیشوند gufo_ دارند."""
from datetime import datetime, timedelta, timezone

import asyncpg

import config
from strategy.results import group

pool: asyncpg.Pool | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS gufo_users (
    id          BIGINT PRIMARY KEY,
    username    TEXT,
    name        TEXT,
    vip_until   TIMESTAMPTZ,
    daily_date  DATE,
    daily_count INT DEFAULT 0,
    blocked     BOOLEAN DEFAULT FALSE,
    joined      TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS gufo_payments (
    id          SERIAL PRIMARY KEY,
    user_id     BIGINT,
    plan        TEXT,
    stars       INT,
    charge_id   TEXT UNIQUE,
    refunded    BOOLEAN DEFAULT FALSE,
    created     TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS gufo_signals (
    id       SERIAL PRIMARY KEY,
    market   TEXT, symbol TEXT, tf TEXT, side TEXT,
    entry    DOUBLE PRECISION, sl DOUBLE PRECISION,
    tp1      DOUBLE PRECISION, tp2 DOUBLE PRECISION, tp3 DOUBLE PRECISION,
    score    INT, leverage INT,
    hit_tp   INT DEFAULT 0,
    status   TEXT DEFAULT 'open',      -- open / sl / be / tp3 / expired
    created  TIMESTAMPTZ DEFAULT now(),
    closed   TIMESTAMPTZ
);
-- true: سیگنال اسکنر که برای همه VIPها ارسال شده | false: از تحلیل دستی کاربر ساخته شده
ALTER TABLE gufo_users ADD COLUMN IF NOT EXISTS lang TEXT;
ALTER TABLE gufo_users ADD COLUMN IF NOT EXISTS exch TEXT;
ALTER TABLE gufo_signals ADD COLUMN IF NOT EXISTS exch TEXT DEFAULT 'toobit';
ALTER TABLE gufo_alerts ADD COLUMN IF NOT EXISTS exch TEXT DEFAULT 'toobit';
ALTER TABLE gufo_signals ADD COLUMN IF NOT EXISTS broadcast BOOLEAN DEFAULT TRUE;
-- src: منشأ سیگنال (scan = اسکنر، manual = تحلیل دستی) · ver: نسخه‌ی استراتژی · exit_price: قیمت بسته شدن
ALTER TABLE gufo_signals ADD COLUMN IF NOT EXISTS src TEXT;
ALTER TABLE gufo_signals ADD COLUMN IF NOT EXISTS ver INT DEFAULT 1;
ALTER TABLE gufo_signals ADD COLUMN IF NOT EXISTS exit_price DOUBLE PRECISION;
UPDATE gufo_signals SET src = CASE WHEN broadcast THEN 'scan' ELSE 'manual' END WHERE src IS NULL;
-- هر کاربر کدام سیگنال را در تحلیل دستی دیده (برای خبر دادن نتیجه)
CREATE TABLE IF NOT EXISTS gufo_views (
    user_id   BIGINT,
    signal_id INT,
    created   TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (user_id, signal_id)
);
-- هشدار قیمت کاربران
CREATE TABLE IF NOT EXISTS gufo_alerts (
    id        SERIAL PRIMARY KEY,
    user_id   BIGINT,
    symbol    TEXT,
    target    DOUBLE PRECISION,
    direction TEXT,                    -- above / below
    created   TIMESTAMPTZ DEFAULT now(),
    fired     TIMESTAMPTZ
);
"""

BACKUP_TABLES = ["gufo_users", "gufo_payments", "gufo_signals", "gufo_views", "gufo_alerts"]


async def init():
    global pool
    pool = await asyncpg.create_pool(config.DATABASE_URL, min_size=1, max_size=5)
    async with pool.acquire() as c:
        await c.execute(SCHEMA)


def now():
    return datetime.now(timezone.utc)


def tehran_today():
    return datetime.now(config.TZ).date()


# ---------- users ----------
async def upsert_user(uid: int, username: str | None, name: str):
    await pool.execute(
        """INSERT INTO gufo_users(id, username, name) VALUES($1,$2,$3)
           ON CONFLICT (id) DO UPDATE SET username=$2, name=$3, blocked=FALSE""",
        uid, username, name)


async def ensure_user(uid: int):
    """برای دادن VIP به کسی که هنوز ربات را استارت نکرده."""
    await pool.execute("INSERT INTO gufo_users(id) VALUES($1) ON CONFLICT DO NOTHING", uid)


async def get_user(uid: int):
    return await pool.fetchrow("SELECT * FROM gufo_users WHERE id=$1", uid)


async def is_vip(uid: int) -> bool:
    if uid in config.ADMIN_IDS:
        return True
    v = await pool.fetchval("SELECT vip_until FROM gufo_users WHERE id=$1", uid)
    return bool(v and v > now())


async def add_vip(uid: int, days: int) -> datetime:
    cur = await pool.fetchval("SELECT vip_until FROM gufo_users WHERE id=$1", uid)
    start = cur if cur and cur > now() else now()
    until = start + timedelta(days=days)
    await pool.execute("UPDATE gufo_users SET vip_until=$2 WHERE id=$1", uid, until)
    return until


async def remove_vip_days(uid: int, days: int):
    await pool.execute(
        "UPDATE gufo_users SET vip_until = vip_until - make_interval(days => $2) WHERE id=$1",
        uid, days)


async def free_left(uid: int) -> int:
    """تعداد تحلیل رایگان باقی‌مانده‌ی امروز (روز به وقت تهران)."""
    row = await pool.fetchrow("SELECT daily_date, daily_count FROM gufo_users WHERE id=$1", uid)
    count = row["daily_count"] if row and row["daily_date"] == tehran_today() else 0
    return max(0, config.FREE_DAILY_LIMIT - count)


async def use_free_quota(uid: int):
    """یک سهمیه مصرف می‌کند (فقط بعد از تحلیل موفق صدا زده شود)."""
    await pool.execute(
        """UPDATE gufo_users
           SET daily_count = CASE WHEN daily_date = $2 THEN daily_count + 1 ELSE 1 END,
               daily_date = $2
           WHERE id=$1""", uid, tehran_today())


async def get_exch(uid: int) -> str | None:
    return await pool.fetchval("SELECT exch FROM gufo_users WHERE id=$1", uid)


async def set_exch(uid: int, exch: str):
    await pool.execute("UPDATE gufo_users SET exch=$2 WHERE id=$1", uid, exch)


async def vip_user_ids(exch: str | None = None) -> list[int]:
    """VIPهای فعالی که این صرافی را انتخاب کرده‌اند + ادمین‌ها (ادمین همیشه همه‌چیز را می‌گیرد).
    exch=None یا 'forex' = همه."""
    if exch in (None, "forex"):
        rows = await pool.fetch("SELECT id FROM gufo_users WHERE vip_until > now() AND NOT blocked")
    else:
        rows = await pool.fetch(
            """SELECT id FROM gufo_users WHERE vip_until > now() AND NOT blocked
               AND COALESCE(exch, $2) = $1""", exch, config.DEFAULT_EXCH)
    return list({r["id"] for r in rows} | set(config.ADMIN_IDS))


async def get_lang(uid: int) -> str | None:
    return await pool.fetchval("SELECT lang FROM gufo_users WHERE id=$1", uid)


async def set_lang(uid: int, lang: str):
    await pool.execute("UPDATE gufo_users SET lang=$2 WHERE id=$1", uid, lang)


async def langs_of(ids) -> dict[int, str]:
    """زبان هر کاربر (پیش‌فرض fa)."""
    rows = await pool.fetch("SELECT id, lang FROM gufo_users WHERE id = ANY($1::bigint[])", list(ids))
    out = {r["id"]: r["lang"] or "fa" for r in rows}
    return {i: out.get(i, "fa") for i in ids}


async def all_user_ids() -> list[int]:
    return [r["id"] for r in await pool.fetch("SELECT id FROM gufo_users WHERE NOT blocked")]


async def mark_blocked(uid: int):
    await pool.execute("UPDATE gufo_users SET blocked=TRUE WHERE id=$1", uid)


# ---------- payments ----------
async def add_payment(uid, plan, stars, charge_id):
    await pool.execute(
        "INSERT INTO gufo_payments(user_id, plan, stars, charge_id) VALUES($1,$2,$3,$4) "
        "ON CONFLICT (charge_id) DO NOTHING", uid, plan, stars, charge_id)


async def get_payment(charge_id):
    return await pool.fetchrow("SELECT * FROM gufo_payments WHERE charge_id=$1", charge_id)


async def mark_refunded(charge_id):
    await pool.execute("UPDATE gufo_payments SET refunded=TRUE WHERE charge_id=$1", charge_id)


# ---------- signals ----------
# فیلتر صرافی: exch=None یعنی همه؛ سیگنال‌های فارکس (منبع داده‌ی مستقل از صرافی) همیشه شامل می‌شوند.
_EX = "($3::text IS NULL OR exch = $3 OR market = 'forex')"


async def open_for(market, symbol, exch=None):
    return await pool.fetch(
        f"SELECT * FROM gufo_signals WHERE market=$1 AND symbol=$2 AND {_EX} AND status='open'",
        market, symbol, exch)


async def find_open(market, symbol, tf, side, exch=None):
    return await pool.fetchrow(
        """SELECT * FROM gufo_signals
           WHERE market=$1 AND symbol=$2 AND tf=$3 AND side=$4 AND status='open'
             AND ($5::text IS NULL OR exch = $5 OR market = 'forex')
           ORDER BY created DESC LIMIT 1""", market, symbol, tf, side, exch)


async def add_signal(market, symbol, tf, sig, broadcast=True, src="scan", ver=None, exch="toobit") -> int:
    tp = sig["tps"]
    return await pool.fetchval(
        """INSERT INTO gufo_signals(market, symbol, tf, side, entry, sl, tp1, tp2, tp3,
                                    score, leverage, broadcast, src, ver, exch)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15) RETURNING id""",
        market, symbol, tf, sig["side"], sig["entry"], sig["sl"], tp[0], tp[1], tp[2],
        sig["score"], sig.get("leverage"), broadcast, src, ver or config.STRATEGY_VER, exch)


async def promote(sid):
    await pool.execute("UPDATE gufo_signals SET broadcast=TRUE WHERE id=$1", sid)


async def open_signals(exch=None):
    return await pool.fetch(
        """SELECT * FROM gufo_signals WHERE status='open'
             AND ($1::text IS NULL OR exch = $1 OR market = 'forex') ORDER BY created DESC""", exch)


async def update_signal(sid, hit_tp, status=None, exit_price=None):
    if status:
        await pool.execute(
            "UPDATE gufo_signals SET hit_tp=$2, status=$3, closed=now(), exit_price=$4 WHERE id=$1",
            sid, hit_tp, status, exit_price)
    else:
        await pool.execute("UPDATE gufo_signals SET hit_tp=$2 WHERE id=$1", sid, hit_tp)


async def add_view(uid, sid):
    await pool.execute(
        "INSERT INTO gufo_views(user_id, signal_id) VALUES($1,$2) ON CONFLICT DO NOTHING",
        uid, sid)


async def viewers(sid) -> list[int]:
    rows = await pool.fetch(
        """SELECT v.user_id FROM gufo_views v JOIN gufo_users u ON u.id = v.user_id
           WHERE v.signal_id=$1 AND NOT u.blocked""", sid)
    return [r["user_id"] for r in rows]


# ---------- results ----------
async def closed_rows(days: int = 30, ver: int | None = None, src: str | None = None,
                      exch: str | None = None):
    """سیگنال‌های بسته‌شده (منقضی‌ِ بدون تارگت حساب نمی‌شود). ver/src اختیاری برای فیلتر."""
    return await pool.fetch(
        """SELECT id, market, symbol, tf, side, status, hit_tp, entry, sl, tp1, tp2, tp3, exit_price, src, ver, exch,
                  created, closed
           FROM gufo_signals
           WHERE status <> 'open' AND NOT (status = 'expired' AND hit_tp = 0)
             AND closed > now() - make_interval(days => $1)
             AND ($2::int IS NULL OR ver = $2)
             AND ($3::text IS NULL OR src = $3)
             AND ($4::text IS NULL OR exch = $4 OR market = 'forex')
           ORDER BY closed DESC""", days, ver, src, exch)


async def stats(days: int = 30, exch: str | None = None) -> dict:
    """خلاصه‌ی نتایج نسخه‌ی فعلی به تفکیک بازار: {market: {total, win, loss, tp3, r}}؛ exch = فقط یک صرافی."""
    return group(await closed_rows(days, ver=config.STRATEGY_VER, exch=exch), lambda r: r["market"])


async def recent_closed(limit: int = 10, exch: str | None = None):
    return await pool.fetch(
        """SELECT id, market, symbol, side, status, hit_tp, entry, sl, tp1, tp2, tp3, exit_price, exch, closed
           FROM gufo_signals
           WHERE status <> 'open' AND NOT (status = 'expired' AND hit_tp = 0) AND ver = $2
             AND ($3::text IS NULL OR exch = $3 OR market = 'forex')
           ORDER BY closed DESC LIMIT $1""", limit, config.STRATEGY_VER, exch)


async def last_closed_for(market, symbol, n: int = 2, exch=None):
    """آخرین سیگنال‌های بسته‌شده‌ی اسکنر روی یک ارز (برای توقف بعد از استاپ)."""
    return await pool.fetch(
        """SELECT status, hit_tp, closed FROM gufo_signals
           WHERE market=$1 AND symbol=$2 AND src='scan' AND status IN ('sl','be','tp3')
             AND ($4::text IS NULL OR exch = $4 OR market = 'forex')
           ORDER BY closed DESC LIMIT $3""", market, symbol, n, exch)


async def last_paper_closed(market, symbol, ver=3):
    """آخرین سیگنال آزمایشی (v3) بسته‌شده‌ی یک ارز برای توقف بعد از استاپ."""
    return await pool.fetchrow(
        """SELECT status, closed FROM gufo_signals
           WHERE market=$1 AND symbol=$2 AND src='paper' AND ver=$3 AND status IN ('sl','be','tp3')
           ORDER BY closed DESC LIMIT 1""", market, symbol, ver)


async def paper_rows(days: int = 365):
    return await pool.fetch(
        """SELECT id, ver, market, symbol, tf, side, status, hit_tp, entry, sl, tp1, tp2, tp3, exit_price, created, closed
           FROM gufo_signals WHERE src='paper' AND created > now() - make_interval(days => $1)
           ORDER BY created DESC""", days)


async def open_dir_count(side: str, exch=None) -> int:
    return await pool.fetchval(
        """SELECT count(*) FROM gufo_signals WHERE status='open' AND src='scan' AND side=$1
             AND ($2::text IS NULL OR exch = $2)""", side, exch)


async def scan_recent_closed(n: int):
    """n سیگنال بسته‌ی اخیر اسکنر (نسخه‌ی فعلی) برای قطع‌کن."""
    return await pool.fetch(
        """SELECT status, hit_tp FROM gufo_signals
           WHERE src='scan' AND ver=$2 AND status <> 'open'
             AND NOT (status = 'expired' AND hit_tp = 0)
           ORDER BY closed DESC LIMIT $1""", n, config.STRATEGY_VER)


# ---------- admin ----------
async def admin_stats():
    return await pool.fetchrow(
        """SELECT (SELECT count(*) FROM gufo_users) AS users,
                  (SELECT count(*) FROM gufo_users WHERE vip_until > now()) AS vips,
                  (SELECT count(*) FROM gufo_users WHERE joined > now() - interval '1 day') AS new_today,
                  (SELECT coalesce(sum(stars),0) FROM gufo_payments WHERE NOT refunded) AS stars_total,
                  (SELECT coalesce(sum(stars),0) FROM gufo_payments
                     WHERE NOT refunded AND created > now() - interval '30 days') AS stars_month,
                  (SELECT count(*) FROM gufo_signals WHERE status='open') AS open_signals""")


async def report_24h():
    return await pool.fetchrow(
        """SELECT (SELECT count(*) FROM gufo_users) AS users,
                  (SELECT count(*) FROM gufo_users WHERE vip_until > now()) AS vips,
                  (SELECT count(*) FROM gufo_users WHERE joined > now() - interval '1 day') AS new_users,
                  (SELECT count(*) FROM gufo_payments
                     WHERE NOT refunded AND created > now() - interval '1 day') AS sales,
                  (SELECT coalesce(sum(stars),0) FROM gufo_payments
                     WHERE NOT refunded AND created > now() - interval '1 day') AS stars,
                  (SELECT count(*) FROM gufo_signals
                     WHERE src <> 'paper' AND created > now() - interval '1 day') AS opened,
                  (SELECT count(*) FROM gufo_signals WHERE src <> 'paper' AND status='open') AS open_now,
                  (SELECT count(*) FROM gufo_signals
                     WHERE src = 'paper' AND created > now() - interval '1 day') AS paper_opened,
                  (SELECT count(*) FROM gufo_signals WHERE src = 'paper' AND status='open') AS paper_open""")


# ---------- backup ----------
async def fetch_table(name: str):
    """(نام ستون‌ها، ردیف‌ها) — name فقط از BACKUP_TABLES می‌آید."""
    assert name in BACKUP_TABLES
    async with pool.acquire() as c:
        stmt = await c.prepare(f"SELECT * FROM {name}")
        cols = [a.name for a in stmt.get_attributes()]
        rows = await stmt.fetch()
    return cols, [list(r.values()) for r in rows]


# ---------- هشدار قیمت ----------
async def add_alert(uid, symbol, target, direction, exch="toobit") -> int:
    return await pool.fetchval(
        "INSERT INTO gufo_alerts(user_id, symbol, target, direction, exch) VALUES($1,$2,$3,$4,$5) RETURNING id",
        uid, symbol, target, direction, exch)


async def user_alerts(uid):
    return await pool.fetch(
        "SELECT * FROM gufo_alerts WHERE user_id=$1 AND fired IS NULL ORDER BY id", uid)


async def delete_alert(uid, aid) -> bool:
    return (await pool.execute(
        "DELETE FROM gufo_alerts WHERE id=$1 AND user_id=$2 AND fired IS NULL", aid, uid)).endswith("1")


async def active_alerts():
    return await pool.fetch("SELECT * FROM gufo_alerts WHERE fired IS NULL")


async def fire_alert(aid):
    await pool.execute("UPDATE gufo_alerts SET fired=now() WHERE id=$1", aid)
