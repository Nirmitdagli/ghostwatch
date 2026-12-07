"""Scoring. Each signal returns points plus a human-readable reason."""
import hashlib
import re
from datetime import date

LIKELY_GHOST = 50
STALE = 25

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


def score_board(history, today=None):
    """history: [(day, {id: job})] for one board, sorted. Scores jobs in the last snapshot.

    Returns {job_id: {"job", "score", "label", "reasons", "reposts"}}.
    """
    if not history:
        return {}
    last_day, current = history[-1]
    today = _day(today) if today else _day(last_day)

    first_seen = {}
    updates = {}
    for day, jobs in history:
        for jid, j in jobs.items():
            first_seen.setdefault(jid, day)
    # updated_at refreshed while text stayed identical
    for (d0, j0), (d1, j1) in zip(history, history[1:]):
        for jid, job in j1.items():
            prev = j0.get(jid)
            if prev and prev.get("updated_at") != job.get("updated_at") and \
                    text_hash(prev.get("text")) == text_hash(job.get("text")):
                updates[jid] = updates.get(jid, 0) + 1

    # jobs that existed earlier but are gone now (candidates for "reposted as a new id")
    gone = {}
    for day, jobs in history[:-1]:
        for jid, j in jobs.items():
            if jid not in current:
                gone[jid] = j
    gone_sh = {jid: shingles(j.get("text")) for jid, j in gone.items()}

    # same posting copied to many locations
    copies = {}
    for jid, j in current.items():
        key = (norm_title(j["title"]), text_hash(j.get("text")))
        copies.setdefault(key, set()).add(j.get("location"))

    out = {}
    for jid, j in current.items():
        pts, reasons = 0, []
        pub = _day(j.get("published_at")) or _day(first_seen[jid])
        days = (today - pub).days if pub else 0
        p = age_points(days)
        if p:
            src = "published date" if j.get("published_at") else "first seen by ghostwatch"
            pts += p
            reasons.append("open %d days (%s) +%d" % (days, src, p))

        sh = shingles(j.get("text"))
        reposts = [gid for gid, g in gone.items()
                   if norm_title(g["title"]) == norm_title(j["title"])
                   and same_location(g.get("location"), j.get("location"))
                   and overlap(gone_sh[gid], sh) >= 0.8]
        if reposts:
            p = 50 if len(reposts) >= 2 else 30
            pts += p
            reasons.append("reposted as a new id %d time(s), same title/location/text +%d" % (len(reposts), p))

        u = updates.get(jid, 0)
        if u:
            p = 15 if u >= 2 else 5
            pts += p
            reasons.append("'updated' date refreshed %d time(s) with identical text +%d" % (u, p))

        if is_talent_pool(j.get("title"), j.get("text")):
            pts += TALENT_POINTS
            reasons.append("talent-pool posting: says it is not a specific vacancy +%d" % TALENT_POINTS)

        n_loc = len(copies[(norm_title(j["title"]), text_hash(j.get("text")))])
        if n_loc >= 5:
            pts += 10
            reasons.append("same posting copied to %d locations +10" % n_loc)

        label = "likely ghost or evergreen" if pts >= LIKELY_GHOST else ("stale, verify" if pts >= STALE else "ok")
        out[jid] = {"job": j, "score": pts, "label": label, "reasons": reasons, "reposts": len(reposts)}
    return out


def company_rate(scored):
    """Share of a board's current jobs that look like ghosts / stale."""
    n = len(scored) or 1
    ghost = sum(1 for s in scored.values() if s["score"] >= LIKELY_GHOST)
    stale = sum(1 for s in scored.values() if STALE <= s["score"] < LIKELY_GHOST)
    return {"jobs": len(scored), "ghost": ghost, "stale": stale,
            "ghost_pct": round(100.0 * ghost / n, 1), "stale_pct": round(100.0 * stale / n, 1)}
