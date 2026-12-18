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


PAPER_TITLES = {3: "v3 · ترند لاین + روند بالاتر", 4: "v4 · شکست دانچین + روند بالاتر",
                5: "v5 · ترند لاین + روند + تارگت ساختاری (متوقف)",
                6: "v6 · شکست دانچین + روند + تارگت ساختاری (متوقف)", 7: "v7 · پرچم + روند بالاتر"}


async def v3_report() -> str:
    """گزارش ادمین: عملکرد زنده‌ی استراتژی‌های آزمایشی (v3، v4) از ابتدا."""
    from strategy.results import group, summarize, winrate
    from ui import card, head, ltr, page, r_str
    rows = await db.paper_rows()
    blocks = [head("🧪", "استراتژی‌های آزمایشی", "ثبت زنده، بدون ارسال به کاربران")]
    for ver, title in PAPER_TITLES.items():
        mine = [r for r in rows if r["ver"] == ver]
        open_n = sum(1 for r in mine if r["status"] == "open")
        closed = [r for r in mine if r["status"] != "open" and not (r["status"] == "expired" and r["hit_tp"] == 0)]
        if not closed:
            blocks.append(f"<b>{title}</b>\nهنوز سیگنال بسته‌شده‌ای نداریم · باز: {open_n}")
            continue
        tot = summarize(closed)
        avg = tot["r"] / tot["total"]
        sides = [f"{k}: {v['total']} · {r_str(v['r'])}" for k, v in group(closed, lambda r: r["side"]).items()]
        note = "نمونه‌ی کم؛ نتیجه‌گیری نکن." if tot["total"] < 30 else "حداقل چند هفته؛ R زنده قبل از کارمزد (≈۰.۰۶R)."
        blocks.append(card([f"<b>{title}</b>",
                            f"📈 {tot['total']} سیگنال · برد {ltr(str(winrate(tot)) + '%')} · باز {open_n}",
                            f"🧮 جمع {r_str(tot['r'])} · میانگین {ltr(f'{avg:+.2f}R')} · برایند {ltr(f'{tot.get(chr(112)+chr(99)+chr(116), 0):+.1f}%')}", " · ".join(sides)])
                      + f"\n<i>{note}</i>")
    return page(*blocks)
