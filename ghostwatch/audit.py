"""Audit a list of job-search matches (e.g. from HiringCafe's Talent Agent).

Input CSV columns (header required):
  hc_url, apply_url, company, title, hc_posted, label, note, board
  - board (optional): ATS board token, for links hosted on the company's own site
    (e.g. careers.foo.com/...?gh_jid=123). Without it ghostwatch guesses.
  - hc_posted: the "posted" date the job site showed you (YYYY-MM-DD)
  - label (optional, your own judgment): ok / ghost / stale / duplicate / wrong_level / fake / closed

For each row it checks, against the company's own job board:
  1. liveness   - is the job still open?
  2. freshness  - does the site's "posted" date match the date on the source board?
  3. apply link - does the apply URL's domain look like it belongs to the company?
"""
import csv
import re
from collections import Counter
from datetime import date
from urllib.parse import urlparse

from . import sources

ATS_HOSTS = ("greenhouse.io", "ashbyhq.com", "lever.co", "myworkdayjobs.com", "workday.com",
             "smartrecruiters.com", "icims.com", "jobvite.com", "rippling.com", "bamboohr.com",
             "workable.com", "taleo.net", "successfactors.com", "oraclecloud.com", "eightfold.ai")
FRESHNESS_TOLERANCE_DAYS = 3
_STOP = {"inc", "llc", "ltd", "the", "co", "corp", "company", "group", "labs", "technologies", "ai"}


def _d(s):
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def _host_matches(host, suffix):
    return host == suffix or host.endswith("." + suffix)


def domain_mismatch(apply_url, company):
    """True if the apply URL's host shows no sign of belonging to the company.

    Allowed: ATS hosts (on a dot boundary, so evil-greenhouse.io is NOT allowed), any company
    name token in the host, or the company's initials as a whole host label (Sony Interactive
    Entertainment -> jobs.sie.com).
    """
    host = (urlparse(apply_url or "").hostname or "").lower()
    if not host or not company or any(_host_matches(host, h) for h in ATS_HOSTS):
        return False
    words = re.findall(r"[a-z0-9]+", company.lower())
    tokens = [t for t in words if len(t) >= 3 and t not in _STOP]
    if not tokens:
        return False
    squashed = re.sub(r"[^a-z0-9]", "", host)
    if any(t in squashed for t in tokens):
        return False
    initials = "".join(w[0] for w in words if w not in _STOP)
    if len(initials) >= 2 and initials in host.split("."):
        return False
    return True


def audit_rows(rows, get=None):
    checker = sources.Checker(get)
    results = []
    for r in rows:
        res = dict(r)
        res.update(status="unknown", source_published=None, date_gap_days=None, flags=[], resolved_board=None)
        link = sources.parse_apply_url(r.get("apply_url"))
        if link:
            status, pub, reason, board = checker.check_link(
                link, r.get("apply_url", ""), r.get("company", ""), (r.get("board") or "").strip())
            res.update(status=status, source_published=pub, resolved_board=board)
            if status == "closed":
                res["flags"].append("closed on the company's own board")
            elif status == "unknown":
                res["flags"].append("not checked: " + reason)
            hc, src = _d(r.get("hc_posted")), _d(pub)
            if hc and src:
                gap = (hc - src).days
                res["date_gap_days"] = gap
                if gap >= FRESHNESS_TOLERANCE_DAYS:
                    res["flags"].append("shown as posted %d days later than the source date (looks fresher than it is)" % gap)
                elif gap <= -FRESHNESS_TOLERANCE_DAYS:
                    res["flags"].append("shown as posted %d days earlier than the source date" % -gap)
        else:
            res["flags"].append("not checked: apply link is not a Greenhouse/Ashby/Lever URL")
        if domain_mismatch(r.get("apply_url"), r.get("company")):
            res["flags"].append("apply link domain does not match the company name")
        results.append(res)
    return results


def summarize(results):
    n = len(results)
    checked = [r for r in results if r["status"] != "unknown"]
    closed = sum(1 for r in checked if r["status"] == "closed")
    dated = [r for r in results if r["date_gap_days"] is not None]
    fresher = sum(1 for r in dated if r["date_gap_days"] >= FRESHNESS_TOLERANCE_DAYS)
    mism = sum(1 for r in results if any("domain does not match" in f for f in r["flags"]))
    labels = Counter((r.get("label") or "").strip() or "unlabeled" for r in results)
    return {"rows": n, "checked": len(checked), "closed": closed, "dated": len(dated),
            "looks_fresher": fresher, "domain_mismatch": mism, "labels": dict(labels)}


def _pct(a, b):
    return "%d/%d (%.0f%%)" % (a, b, 100.0 * a / b) if b else "0/0"


def render(results):
    s = summarize(results)
    lines = ["# Match audit", "",
             "- Matches audited: %d" % s["rows"],
             "- Liveness checked (Greenhouse/Ashby/Lever links): %d (the rest are 'not checked', see flags)" % s["checked"],
             "- Already closed on the company's board: %s" % _pct(s["closed"], s["checked"]),
             "- Posted date looks fresher than the source: %s" % _pct(s["looks_fresher"], s["dated"]),
             "- Apply link domain doesn't match company: %s" % _pct(s["domain_mismatch"], s["rows"]),
             "- Your labels: " + ", ".join("%s %d" % kv for kv in sorted(s["labels"].items())),
             "", "| Company | Title | Status | Date gap (days) | Flags |", "|---|---|---|---|---|"]
    cell = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    for r in results:
        lines.append("| %s | %s | %s | %s | %s |" % tuple(map(cell, (
            r.get("company", ""), r.get("title", ""), r["status"],
            "" if r["date_gap_days"] is None else r["date_gap_days"], "; ".join(r["flags"]) or "-"))))
    return "\n".join(lines) + "\n"


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
