"""Scoring. Each signal returns points plus a human-readable reason."""
import hashlib
import re
from datetime import date

LIKELY_GHOST = 50
STALE = 30

# Talent-pool wording must describe the posting itself. Bare phrases like "evergreen",
# "talent pool" or "future opportunities" fire on ordinary job text (marketing "evergreen
# programs", recruiters "sourcing niche talent pools"), so the text pattern only matches
# self-descriptions. Tuned on 2,420 live postings (2026-12-07): 2 hits, both real.
_TALENT_TITLE = re.compile(
    r"talent (?:pool|community|network)|general application|expression of interest|"
    r"evergreen|future opportunit", re.I)
_TALENT = re.compile(
    r"\bthis (?:is|role is|posting is|position is) (?:a|an|our) (?:general |evergreen )?"
    r"(?:talent pool|talent community|pipeline|evergreen|general application|expression of interest)|"
    r"\bhow (?:the|our) talent (?:pool|community) works|"
    r"\b(?:join|submit to|apply to|be added to|added to) our talent (?:pool|community|network)|"
    r"\bgeneral expression of interest|"
    r"\bnot (?:a|tied to a|for a) (?:specific|current|particular) (?:vacancy|opening|role|position|requisition)|"
    r"\b(?:no|not any) (?:current|immediate) (?:openings|vacancies)|"
    r"\b(?:future|upcoming) (?:openings|vacancies|roles|positions) (?:as they|that may|when they)|"
    r"\bevergreen (?:role|requisition|req|posting|position|opening|job)s?\b|"
    r"\balways accepting applications\b|\bgeneral application\b", re.I)


def is_talent_pool(title, text):
    return bool(_TALENT_TITLE.search(title or "") or _TALENT.search(text or ""))
_WORD = re.compile(r"[a-z0-9]+")


def norm_title(t):
    return " ".join(_WORD.findall((t or "").lower()))


def text_hash(t):
    return hashlib.sha1(" ".join(_WORD.findall((t or "").lower())).encode()).hexdigest()


def shingles(text, n=3):
    w = _WORD.findall((text or "").lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def overlap(a, b):
    """Share of 3-word runs in common, relative to the shorter text."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def _day(s):
    return date.fromisoformat(s[:10]) if s else None


def age_points(days):
    """On live boards a third of postings are 90+ days old (2,420 postings, 2026-12-07), so age
    is weak evidence. Alone it reaches 'stale, verify' only at a year; it never says 'ghost'."""
    if days >= 365:
        return 25
    if days >= 180:
        return 15
    if days >= 90:
        return 10
    if days >= 60:
        return 5
    return 0


TALENT_POINTS = 50  # the posting says it is not a real req; enough on its own


_REMOTE = re.compile(r"\b(remote|anywhere|distributed|work from home|wfh)\b", re.I)
_LOC_NOISE = {"us", "usa", "united", "states", "of", "america", "hybrid", "onsite", "on", "site", "office", "or", "and"}


def norm_location(loc):
    """Normalize a location string for repost matching.
    'Remote - US', 'Remote (United States)', 'US Remote' -> 'remote';
    'New York, NY' / 'New York City, NY, USA' share the token set {new, york, ny} etc."""
    if _REMOTE.search(loc or ""):
        return frozenset({"remote"})
    return frozenset(w for w in _WORD.findall((loc or "").lower()) if w not in _LOC_NOISE)


def same_location(a, b):
    na, nb = norm_location(a), norm_location(b)
    if na == nb:
        return True
    if not na or not nb:
        return False
    return na <= nb or nb <= na  # one is a more specific spelling of the other


_PAY_NUM = r"\d{1,3}(?:[,.]\d{3})*(?:\.\d+)?\s?[kKmM]?"
_PAY_CUR = r"(?:[$£€]|USD\s?|US\$)"
# a currency amount, a dash or "to", then a second amount: "$150,000 - $200,000", "$200-230K",
# "$65 to $85/hour", "USD 120k-150k". A lone amount ("$500 home office stipend") does not count.
_PAY_UNIT = r"(?:\s?(?:/\s?(?:hr|hour|yr|year)|per hour|an? hour|hourly))?"
_PAY_IN_TEXT = re.compile(
    _PAY_CUR + r"\s?" + _PAY_NUM + _PAY_UNIT + r"\s*(?:-|–|—|to)\s*" + _PAY_CUR + r"?\s?" + _PAY_NUM
    # a single hourly rate ("$41 an hour", "$41/hr") also discloses pay
    + r"|" + _PAY_CUR + r"\s?\d{1,3}(?:\.\d+)?\s?(?:/\s?(?:hr|hour)|per hour|an? hour)", re.I)
# US places with a pay-transparency law for job postings (CA, NY, CO, WA, IL, MD, MA, HI, MN, VT, NJ, DC)
_PAY_LAW = re.compile(
    r"\b(california|san francisco|los angeles|bay area|palo alto|mountain view|sunnyvale|san mateo|san jose|"
    r"oakland|san diego|irvine|new york|nyc|brooklyn|colorado|denver|boulder|washington|seattle|bellevue|"
    r"redmond|illinois|chicago|maryland|baltimore|massachusetts|boston|cambridge, ma|hawaii|honolulu|"
    r"minnesota|minneapolis|vermont|new jersey|jersey city)\b|,\s*(ca|ny|co|wa|il|md|ma|hi|mn|vt|nj|dc)\b", re.I)

AGE_CAP = 49         # asymptote of the age curve: age alone never reaches LIKELY_GHOST
AGE_SOFTNESS = 35    # how fast the curve bends toward AGE_CAP
TWIN_POINTS = 10     # a newer copy of the same role, same place, is open alongside this one
TWIN_GAP_DAYS = 90
EVERGREEN_DAYS = 730  # open two years or more: a pipeline posting that never closes, whatever the score

VERDICTS = ("likely ghost", "evergreen", "stale, verify", "ok")


def verdict(points, days_open):
    """Ghost needs evidence beyond age (talent pool, reposts, bumps). Evergreen is age past two years.
    Stale is old for the company. Order matters: evidence of a ghost wins over age."""
    if points >= LIKELY_GHOST:
        return "likely ghost"
    if days_open >= EVERGREEN_DAYS:
        return "evergreen"
    if points >= STALE:
        return "stale, verify"
    return "ok"
BUMP_POINTS = 15
BUMP_MIN_DAYS = 120
SELECTIVE_UPDATES = 0.5  # boards touching fewer than half their postings in a week update selectively


def pay_status(job):
    """{'required': bool, 'disclosed': bool|None}. None = unknown (snapshot predates pay collection)."""
    required = bool(_PAY_LAW.search(job.get("location") or ""))
    if _PAY_IN_TEXT.search(job.get("text") or "") or job.get("pay_summary"):
        return {"required": required, "disclosed": True}
    if "pay_summary" not in job:
        return {"required": required, "disclosed": None}
    return {"required": required, "disclosed": False}


def _pctile(sorted_vals, v):
    """Share of values strictly below v."""
    import bisect
    return bisect.bisect_left(sorted_vals, v) / len(sorted_vals) if sorted_vals else 0.0


def age_component(days, company_median, team_median=None):
    """Points for being old *for this company and team* plus being old in absolute terms.

    raw = 10*log2(days / baseline) + 10*log2(days / 180), where baseline is the company's median age or
    its team's (5+ postings), whichever is higher: a slow-hiring team is not punished for being slow.
    The raw value is bent onto a smooth curve, AGE_CAP * (1 - e^(-raw/AGE_SOFTNESS)), so ages never pile
    up on one capped number (741 and 1,704 days score differently) and age alone stays under LIKELY_GHOST.
    Nothing below 90 days."""
    import math
    if days < 90:
        return 0
    base = max(company_median, team_median or 0, 14)
    raw = max(0.0, 10 * math.log2(days / base)) + (10 * math.log2(days / 180) if days > 180 else 0.0)
    return int(round(AGE_CAP * (1 - math.exp(-raw / AGE_SOFTNESS))))


def score_board(history, today=None, company=None):
    """history: [(day, {id: job})] for one board, sorted. Scores jobs in the last snapshot.

    Returns {job_id: {"job", "score", "label", "reasons", "components", "reposts", "days_open",
                      "age_pctile", "age_ratio", "pay"}}.
    Each component is {"key", "label", "points", "detail"}; reasons are the same in one line each.
    """
    if not history:
        return {}
    last_day, current = history[-1]
    today = _day(today) if today else _day(last_day)
    company = company or "this company"

    first_seen, updates = {}, {}
    for day, jobs in history:
        for jid in jobs:
            first_seen.setdefault(jid, day)
    for (d0, j0), (d1, j1) in zip(history, history[1:]):
        for jid, job in j1.items():
            prev = j0.get(jid)
            if prev and prev.get("updated_at") != job.get("updated_at") and \
                    text_hash(prev.get("text")) == text_hash(job.get("text")):
                updates[jid] = updates.get(jid, 0) + 1

    gone = {}
    for day, jobs in history[:-1]:
        for jid, j in jobs.items():
            if jid not in current:
                gone[jid] = j
    gone_sh = {jid: shingles(j.get("text")) for jid, j in gone.items()}

    copies = {}
    for jid, j in current.items():
        copies.setdefault((norm_title(j["title"]), text_hash(j.get("text"))), set()).add(j.get("location"))

    def open_days(jid, j):
        pub = _day(j.get("published_at")) or _day(first_seen[jid])
        return (today - pub).days if pub else 0

    ages = {jid: open_days(jid, j) for jid, j in current.items()}
    sorted_ages = sorted(ages.values())
    median = sorted_ages[len(sorted_ages) // 2] if sorted_ages else 0

    team_ages, by_title = {}, {}
    for jid, j in current.items():
        team_ages.setdefault(j.get("department") or "", []).append(ages[jid])
        by_title.setdefault(norm_title(j["title"]), []).append(jid)
    team_median = {t: sorted(a)[len(a) // 2] for t, a in team_ages.items() if t and len(a) >= 5}

    # does this board touch 'updated_at' selectively (meaningful) or in bulk (noise)?
    with_upd = [j for j in current.values() if j.get("updated_at")]
    recent = [j for j in with_upd if 0 <= (today - _day(j["updated_at"])).days <= 7]
    share_recent = len(recent) / len(with_upd) if with_upd else 1.0
    selective = bool(with_upd) and share_recent < SELECTIVE_UPDATES

    out = {}
    for jid, j in current.items():
        comps = []
        days = ages[jid]
        src = "published" if j.get("published_at") else "first seen"
        pct = _pctile(sorted_ages, days)
        ratio = days / max(median, 1)
        team = j.get("department") or ""
        tm = team_median.get(team)
        p = age_component(days, median, tm)
        if p:
            rank = ("the oldest of its %d postings" % len(sorted_ages) if days >= sorted_ages[-1]
                    else "older than %d%% of its postings" % min(99, int(100 * pct)))
            team_note = ("; its %s team's median is %d days" % (team, tm)) if tm else ""
            comps.append({"key": "age", "label": "Old for %s" % company, "points": p,
                          "detail": "open %d days (%s), %.1fx %s's median of %d days%s; %s"
                                    % (days, src, ratio, company, median, team_note, rank)})

        newer = [o for o in by_title[norm_title(j["title"])] if o != jid
                 and ages[o] <= days - TWIN_GAP_DAYS
                 and same_location(current[o].get("location"), j.get("location"))]
        if newer and p:
            gap = days - max(ages[o] for o in newer)
            comps.append({"key": "twin", "label": "Newer copy open", "points": TWIN_POINTS,
                          "detail": "%s opened the same role in the same place %d days later and kept this one up"
                                    % (company, gap)})

        if selective and j.get("updated_at") and days >= BUMP_MIN_DAYS and \
                0 <= (today - _day(j["updated_at"])).days <= 7:
            comps.append({"key": "bumped", "label": "Bumped this week", "points": BUMP_POINTS,
                          "detail": "edited in the last 7 days despite being open %d days (%s touched only %d%% of "
                                    "its postings this week)" % (days, company, round(100 * share_recent))})

        sh = shingles(j.get("text"))
        reposts = [gid for gid, g in gone.items()
                   if norm_title(g["title"]) == norm_title(j["title"])
                   and same_location(g.get("location"), j.get("location"))
                   and overlap(gone_sh[gid], sh) >= 0.8]
        if reposts:
            p = 50 if len(reposts) >= 2 else 30
            comps.append({"key": "repost", "label": "Reposted", "points": p,
                          "detail": "taken down and reposted as a new listing %d time(s), same title, place and text"
                                    % len(reposts)})

        u = updates.get(jid, 0)
        if u:
            p = 15 if u >= 2 else 5
            comps.append({"key": "refreshed", "label": "Fake freshness", "points": p,
                          "detail": "'updated' date moved %d time(s) while the text stayed identical" % u})

        if is_talent_pool(j.get("title"), j.get("text")):
            comps.append({"key": "talent", "label": "Talent pool", "points": TALENT_POINTS,
                          "detail": "the posting says it is a talent pool, not a specific vacancy"})

        n_loc = len(copies[(norm_title(j["title"]), text_hash(j.get("text")))])
        if n_loc >= 5:
            comps.append({"key": "copies", "label": "Copied everywhere", "points": 10,
                          "detail": "the same posting is listed in %d locations" % n_loc})

        pts = sum(c["points"] for c in comps)
        label = verdict(pts, days)
        out[jid] = {"job": j, "score": pts, "label": label, "components": comps,
                    "reasons": ["%s +%d" % (c["detail"], c["points"]) for c in comps],
                    "reposts": len(reposts), "days_open": days, "age_pctile": pct, "age_ratio": ratio,
                    "pay": pay_status(j)}
    return out


def company_rate(scored):
    """Share of a board's current jobs by verdict."""
    n = len(scored) or 1
    c = {v: sum(1 for s in scored.values() if s["label"] == v) for v in VERDICTS}
    return {"jobs": len(scored), "ghost": c["likely ghost"], "evergreen": c["evergreen"], "stale": c["stale, verify"],
            "ghost_pct": round(100.0 * c["likely ghost"] / n, 1), "evergreen_pct": round(100.0 * c["evergreen"] / n, 1),
            "stale_pct": round(100.0 * c["stale, verify"] / n, 1)}
