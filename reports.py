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
    allv = await db.closed_rows(365)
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
