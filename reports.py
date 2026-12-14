"""گزارش‌های ادمین: عملکرد تحلیل‌های دستی در برابر اسکنر."""
import config
import db
from strategy.results import group, merge, summarize
from strategy.signals import sum_line


def _by(rows, key):
    return group(rows, key)


def _fmt_group(g: dict, order=None) -> str:
    keys = order or sorted(g)
    return "\n".join(f"   {k}: {sum_line(g[k])}" for k in keys if k in g and g[k]["total"])


async def admin_breakdown() -> str:
    cur = await db.closed_rows(30, ver=config.STRATEGY_VER)
    allv = [r for r in await db.closed_rows(365) if r["src"] != "paper"]
    man = [r for r in cur if r["src"] == "manual"]
    scan = [r for r in cur if r["src"] == "scan"]

    out = [f"👑 <b>تحلیل دستی در برابر اسکنر</b>\nنسخه‌ی استراتژی {config.STRATEGY_VER} · ۳۰ روز اخیر\n"]
    out.append("🖐 <b>دستی (کاربرها)</b>: " + (sum_line(summarize(man)) if man else "هنوز داده‌ای نیست"))
    if man:
        tf_order = [t for t in config.TIMEFRAMES if any(r["tf"] == t for r in man)]
        out.append("  تایم‌فریم:\n" + _fmt_group(_by(man, lambda r: r["tf"]), tf_order))
        out.append("  جهت:\n" + _fmt_group(_by(man, lambda r: r["side"])))
        out.append("  بازار:\n" + _fmt_group(_by(man, lambda r: r["market"])))
    out.append("\n🦉 <b>اسکنر</b>: " + (sum_line(summarize(scan)) if scan else "هنوز داده‌ای نیست"))
    if scan:
        out.append("  جهت:\n" + _fmt_group(_by(scan, lambda r: r["side"])))

    old = [r for r in allv if r["ver"] != config.STRATEGY_VER]
    out.append("\n📦 <b>نسخه‌های قبلی (در دیتابیس می‌مانند)</b>: "
               + (sum_line(summarize(old)) if old else "—"))
    tot = merge([summarize(allv)]) if allv else None
    if tot:
        out.append("📦 <b>همه‌ی نسخه‌ها از ابتدا</b>: " + sum_line(tot))
    out.append("\nℹ️ آمار عمومی فقط سیگنال‌های نسخه‌ی فعلی را نشان می‌دهد؛ این صفحه همه را.")
    return "\n".join(out)


async def v3_report() -> str:
    """گزارش ادمین: عملکرد زنده‌ی v3 (آزمایشی) از ابتدا."""
    from strategy.results import group, realized_r, summarize, winrate
    from ui import card, head, ltr, page, r_str
    rows = await db.paper_rows()
    open_n = sum(1 for r in rows if r["status"] == "open")
    closed = [r for r in rows if r["status"] != "open" and not (r["status"] == "expired" and r["hit_tp"] == 0)]
    if not closed:
        return page(head("🧪", "v3 آزمایشی", "ترند لاین + روند بالاتر"),
                    f"هنوز سیگنال بسته‌شده‌ای نداریم. باز: {open_n}")
    tot = summarize(closed)
    avg = tot["r"] / tot["total"]
    by_side = group(closed, lambda r: r["side"])
    by_coin = group(closed, lambda r: r["symbol"])
    sides = [f"{k}: {v['total']} · برد {ltr(str(winrate(v)) + '%')} · {r_str(v['r'])}" for k, v in by_side.items()]
    coins = [f"▫️ {k}: {v['total']} · {r_str(v['r'])}" for k, v in
             sorted(by_coin.items(), key=lambda kv: -kv[1]["total"])]
    note = "نمونه‌ی کم؛ هنوز نتیجه‌گیری نکن." if tot["total"] < 30 else \
        "بک‌تست میانگین ‎+0.13 تا +0.19R‎ (بعد از کارمزد) داشت؛ R زنده قبل از کارمزد است (حدود ۰.۰۶R کم کن)."
    return page(head("🧪", "v3 آزمایشی", "ترند لاین + روند بالاتر · از ابتدا"),
                card([f"📈 {tot['total']} سیگنال · برد {ltr(str(winrate(tot)) + '%')}",
                      f"🧮 جمع {r_str(tot['r'])} · میانگین {ltr(f'{avg:+.2f}R')}",
                      f"🔔 باز: {open_n}"]),
                "\n".join(sides), "\n".join(coins), f"<i>{note}</i>")
