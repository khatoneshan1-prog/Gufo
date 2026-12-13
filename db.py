"""دیتابیس Postgres (Neon) با asyncpg."""
from datetime import date, datetime, timedelta, timezone

import asyncpg

import config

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
"""


async def init():
    global pool
    pool = await asyncpg.create_pool(config.DATABASE_URL, min_size=1, max_size=5)
    async with pool.acquire() as c:
        await c.execute(SCHEMA)


def now():
    return datetime.now(timezone.utc)


# ---------- users ----------
async def upsert_user(uid: int, username: str | None, name: str):
    await pool.execute(
        """INSERT INTO gufo_users(id, username, name) VALUES($1,$2,$3)
           ON CONFLICT (id) DO UPDATE SET username=$2, name=$3, blocked=FALSE""",
        uid, username, name)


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


async def use_free_quota(uid: int) -> int | None:
    """یک سهمیه مصرف می‌کند و باقی‌مانده را برمی‌گرداند؛ None یعنی تمام شده."""
    today = date.today()
    row = await pool.fetchrow("SELECT daily_date, daily_count FROM gufo_users WHERE id=$1", uid)
    count = row["daily_count"] if row and row["daily_date"] == today else 0
    if count >= config.FREE_DAILY_LIMIT:
        return None
    await pool.execute("UPDATE gufo_users SET daily_date=$2, daily_count=$3 WHERE id=$1",
                       uid, today, count + 1)
    return config.FREE_DAILY_LIMIT - count - 1


async def vip_user_ids() -> list[int]:
    rows = await pool.fetch(
        "SELECT id FROM gufo_users WHERE vip_until > now() AND NOT blocked")
    return [r["id"] for r in rows]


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
async def has_open_signal(market, symbol) -> bool:
    return bool(await pool.fetchval(
        "SELECT 1 FROM gufo_signals WHERE market=$1 AND symbol=$2 AND status='open'", market, symbol))


async def add_signal(market, symbol, tf, sig) -> int:
    tp = sig["tps"]
    return await pool.fetchval(
        """INSERT INTO gufo_signals(market, symbol, tf, side, entry, sl, tp1, tp2, tp3, score, leverage)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11) RETURNING id""",
        market, symbol, tf, sig["side"], sig["entry"], sig["sl"], tp[0], tp[1], tp[2],
        sig["score"], sig.get("leverage"))


async def open_signals():
    return await pool.fetch("SELECT * FROM gufo_signals WHERE status='open' ORDER BY created DESC")


async def update_signal(sid, hit_tp, status=None):
    if status:
        await pool.execute(
            "UPDATE gufo_signals SET hit_tp=$2, status=$3, closed=now() WHERE id=$1",
            sid, hit_tp, status)
    else:
        await pool.execute("UPDATE gufo_signals SET hit_tp=$2 WHERE id=$1", sid, hit_tp)


async def stats(days: int = 30):
    rows = await pool.fetch(
        """SELECT market, status, hit_tp FROM gufo_signals
           WHERE status <> 'open' AND created > now() - make_interval(days => $1)""", days)
    out = {}
    for r in rows:
        m = out.setdefault(r["market"], {"total": 0, "win": 0, "tp3": 0, "loss": 0})
        if r["status"] == "expired" and r["hit_tp"] == 0:
            continue   # منقضی بدون نتیجه حساب نمی‌شود
        m["total"] += 1
        if r["hit_tp"] >= 1:
            m["win"] += 1
        else:
            m["loss"] += 1
        if r["hit_tp"] >= 3:
            m["tp3"] += 1
    return out


async def admin_stats():
    return await pool.fetchrow(
        """SELECT (SELECT count(*) FROM gufo_users) AS users,
                  (SELECT count(*) FROM gufo_users WHERE vip_until > now()) AS vips,
                  (SELECT count(*) FROM gufo_users WHERE joined > now() - interval '1 day') AS new_today,
                  (SELECT coalesce(sum(stars),0) FROM gufo_payments WHERE NOT refunded) AS stars_total,
                  (SELECT coalesce(sum(stars),0) FROM gufo_payments
                     WHERE NOT refunded AND created > now() - interval '30 days') AS stars_month,
                  (SELECT count(*) FROM gufo_signals WHERE status='open') AS open_signals""")
