"""Export scored boards as JSON for the dashboard: {rows, meta} per file.

  python -m ghostwatch export --out-dir dashboard
    -> dashboard/boards.json   one row per board (jobs, likely ghost, stale, rates)
    -> dashboard/flagged.json  one row per flagged posting (score >= 25), copies shown once
"""
import json
import os
from datetime import date

from .signals import LIKELY_GHOST, STALE, company_rate

_HERE = os.path.abspath(__file__)


def _code():
    with open(_HERE, encoding="utf-8") as f:
        return f.read()


def _days_open(job, today):
    pub = (job.get("published_at") or "")[:10]
    try:
        return (today - date.fromisoformat(pub)).days
    except ValueError:
        return None


def board_rows(scored_by_board):
    rows = []
    for (source, board), scored in sorted(scored_by_board.items()):
        r = company_rate(scored)
        ages = sorted(s.get("days_open", 0) for s in scored.values())
        # Only judge pay on snapshots that collected it: on older ones a posting counts as 'known'
        # only when pay is in the text, which would make every board look 100% transparent.
        collected = any("pay_summary" in s["job"] for s in scored.values())
        pays = [s.get("pay") or {} for s in scored.values()]
        req = [p for p in pays if p.get("required")]
        known = [p for p in req if p.get("disclosed") is not None] if collected else []
        rows.append({"board": board, "source": source, "jobs": r["jobs"], "likely_ghost": r["ghost"],
                     "evergreen": r["evergreen"], "stale": r["stale"], "ghost_pct": r["ghost_pct"],
                     "evergreen_pct": r["evergreen_pct"], "stale_pct": r["stale_pct"],
                     "median_days_open": ages[len(ages) // 2] if ages else None,
                     "pay_law_postings": len(req),
                     # None = this snapshot predates pay collection for this board: unknown, not 'hidden'
                     "pay_disclosed_pct": round(100.0 * sum(1 for p in known if p["disclosed"]) / len(known), 1)
                     if known else None})
    return rows


def flagged_rows(scored_by_board, today, min_score=STALE):
    """One row per flagged posting. Same-title postings are kept as separate rows, so every count on
    the page (headline, filters, cards) counts the same thing."""
    rows = []
    items = [(s["score"], key, jid, s) for key, scored in scored_by_board.items()
             for jid, s in scored.items() if s["score"] >= min_score or s.get("label") == "evergreen"]
    for score, (source, board), jid, s in sorted(items, key=lambda x: (-x[0], x[1], x[3]["job"]["title"])):
        j = s["job"]
        pay = s.get("pay") or {}
        rows.append({"id": "%s:%s:%s" % (source, board, jid), "score": score,
                     "verdict": s.get("label") or ("likely ghost" if score >= LIKELY_GHOST else "stale, verify"),
                     "title": j["title"], "location": j.get("location") or "", "board": board,
                     "department": j.get("department") or "",
                     "days_open": s.get("days_open", _days_open(j, today)),
                     "age_ratio": round(s.get("age_ratio", 0), 1),
                     "reasons": "; ".join(s["reasons"]),
                     "components": [{"key": c["key"], "label": c["label"], "points": c["points"],
                                     "detail": c["detail"]} for c in s.get("components", [])],
                     "pay_required": bool(pay.get("required")), "pay_disclosed": pay.get("disclosed"),
                     "pay_summary": j.get("pay_summary") or "",
                     "url": j.get("url") or ""})
    return rows


def export(scored_by_board, out_dir, snapshot_day, n_days):
    os.makedirs(out_dir, exist_ok=True)
    today = date.fromisoformat(snapshot_day)
    meta = [{"label": "export.py", "value": _code(), "type": "code", "lang": "python"},
            {"label": "Command", "value": "python -m ghostwatch export"},
            {"label": "Latest snapshot", "value": snapshot_day},
            {"label": "Days of history", "value": str(n_days)}]
    paths = []
    for name, rows in (("boards", board_rows(scored_by_board)),
                       ("flagged", flagged_rows(scored_by_board, today))):
        p = os.path.join(out_dir, name + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"rows": rows, "meta": meta}, f, indent=1)
        paths.append(p)
    return paths
