"""Keep the README's numbers in step with the latest scan.

The daily workflow calls `python -m ghostwatch readme`, which rewrites only the text between
<!-- stats:NAME --> and <!-- /stats:NAME --> markers, from the same scored data the site is built from.
"""
import re

from .export import board_rows
from .signals import EVERGREEN_DAYS


def _fmt(n):
    return "{:,}".format(n)


def _name(board, names):
    return names.get(board) or board.replace("-", " ").title()


def stats_blocks(scored_by_board, day, names):
    allj = [((src, b), s) for (src, b), sc in scored_by_board.items() for s in sc.values()]
    n = len(allj)
    by = {v: [x for x in allj if x[1]["label"] == v] for v in ("likely ghost", "evergreen", "stale, verify", "ok")}
    oldest_key, oldest = max(allj, key=lambda x: x[1]["days_open"]) if allj else ((None, None), None)
    ncos = len(scored_by_board)

    tldr = ("On the %s scan: %s open postings, %d open two years or more" % (day, _fmt(n), len(by["evergreen"])))
    if oldest:
        tldr += ", %s's oldest open for %s days" % (_name(oldest_key[1], names), _fmt(oldest["days_open"]))
    tldr += "."

    ghost_cos = sorted({_name(k[1], names) for k, _ in by["likely ghost"]})
    talent = sum(1 for _, s in by["likely ghost"] if any(c["key"] == "talent" for c in s["components"]))
    ghost_what = "Evidence beyond age: talent-pool wording, reposts or quiet edits"
    if by["likely ghost"]:
        ghost_what += " (%s; %d of them describe themselves as a talent pool)" % (", ".join(ghost_cos), talent)
    three = sum(1 for _, s in by["evergreen"] if s["days_open"] >= 1095)
    ever_what = "Open %d+ days; %d of them three years or more" % (EVERGREEN_DAYS, three)
    if oldest and oldest["label"] == "evergreen":
        same_day = [s for k, s in by["evergreen"] if k == oldest_key
                    and s["job"].get("published_at", "")[:10] == oldest["job"].get("published_at", "")[:10]]
        ever_what += (". Oldest: %s, %s days, %.0fx the company's typical posting"
                      % (_name(oldest_key[1], names), _fmt(oldest["days_open"]), oldest["age_ratio"]))
        if len(same_day) > 1:
            ever_what += " (%d roles published the same day, %s)" % (len(same_day), oldest["job"]["published_at"][:10])

    rows = [("Likely ghost", by["likely ghost"], ghost_what), ("Evergreen", by["evergreen"], ever_what),
            ("Going stale", by["stale, verify"], "Several times older than both the company's and the team's typical posting"),
            ("OK", by["ok"], "")]
    table = ["%d companies, %s open postings. Every count here and on the live page is a count of postings: "
             "a role listed in two cities is two postings." % (ncos, _fmt(n)), "",
             "| Verdict | Count | What it means |", "|---|---|---|"]
    table += ["| %s | %s | %s |" % (v, _fmt(len(xs)), w) for v, xs, w in rows]

    pay = [r for r in board_rows(scored_by_board) if r["pay_disclosed_pct"] is not None and r["pay_law_postings"]]
    full = sum(1 for r in pay if r["pay_disclosed_pct"] >= 100)
    pay_line = ("Pay transparency, for postings in places with a pay-range law (CA, NY, CO, WA, IL and others): "
                "%d of %d companies list a range on every one." % (full, len(pay)))
    worst = min(pay, key=lambda r: r["pay_disclosed_pct"]) if pay else None
    if worst and worst["pay_disclosed_pct"] < 100:
        missing = round(worst["pay_law_postings"] * (1 - worst["pay_disclosed_pct"] / 100.0))
        pay_line += " Lowest: %s at %.0f%% (%d of %d such postings without one)." % (
            _name(worst["board"], names), worst["pay_disclosed_pct"], missing, worst["pay_law_postings"])
    table += ["", pay_line]
    return {"tldr": tldr, "findings": "\n".join(table), "scan": day}


def update_readme(text, blocks):
    for k, v in blocks.items():
        pat = re.compile(r"(<!-- stats:%s -->)(.*?)(<!-- /stats:%s -->)" % (k, k), re.S)
        text = pat.sub(lambda m: m.group(1) + ("\n" + v + "\n" if "\n" in v else v) + m.group(3), text)
    return text
