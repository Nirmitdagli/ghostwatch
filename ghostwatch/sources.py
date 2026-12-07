"""Fetch and normalize public job-board data.

Normalized job dict keys:
  source, board, id, title, location, url, published_at, updated_at, text
Dates are ISO strings (YYYY-MM-DD...) or None.
"""
import html
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

USER_AGENT = "ghostwatch/0.3 (+https://github.com/Nirmitdagli/ghostwatch)"
TIMEOUT = 20

GREENHOUSE_BOARD = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true&pay_transparency=true"
ASHBY_BOARD = "https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true"
LEVER_BOARD = "https://api.lever.co/v0/postings/{board}?mode=json"


class NotFound(Exception):
    """The board or job does not exist (HTTP 404)."""


def http_get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise NotFound(url) from e
        raise


_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def strip_html(s):
    if not s:
        return ""
    s = html.unescape(html.unescape(s))  # Greenhouse double-escapes content
    return _WS.sub(" ", _TAG.sub(" ", s)).strip()


def _ms_to_iso(ms):
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _names(items):
    return ", ".join(sorted({(i or {}).get("name") or "" for i in (items or []) if (i or {}).get("name")}))


def _gh_pay(ranges):
    """Greenhouse pay_input_ranges (only with ?pay_transparency=true) -> '$120,000 - $150,000 USD'."""
    out = []
    for r in ranges or []:
        lo, hi, cur = r.get("min_cents"), r.get("max_cents"), r.get("currency_type") or ""
        if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and hi > 0:
            out.append("%s - %s %s" % ("{:,.0f}".format(lo / 100), "{:,.0f}".format(hi / 100), cur))
    return "; ".join(out)


def parse_greenhouse(board, payload):
    out = []
    for j in payload.get("jobs", []):
        loc = (j.get("location") or {}).get("name") or ""
        out.append({
            "source": "greenhouse", "board": board, "id": str(j.get("id")),
            "title": j.get("title") or "", "location": loc,
            "url": j.get("absolute_url") or "",
            "published_at": j.get("first_published"),
            "updated_at": j.get("updated_at"),
            "department": _names(j.get("departments")),
            "pay_summary": _gh_pay(j.get("pay_input_ranges")),
            "text": strip_html(j.get("content")),
        })
    return out


def _ashby_pay(comp):
    if not isinstance(comp, dict):
        return ""
    for key in ("scrapeableCompensationSalarySummary", "compensationTierSummary"):
        v = comp.get(key)
        if isinstance(v, str) and re.search(r"\d", v):
            return v.strip()
    return ""


def parse_ashby(board, payload):
    out = []
    for j in payload.get("jobs", []):
        if j.get("isListed") is False:
            continue
        out.append({
            "source": "ashby", "board": board, "id": str(j.get("id")),
            "title": j.get("title") or "", "location": j.get("location") or "",
            "url": j.get("jobUrl") or j.get("applyUrl") or "",
            "published_at": j.get("publishedAt"),
            "updated_at": j.get("updatedAt"),
            "department": " / ".join(x for x in (j.get("department"), j.get("team")) if x and isinstance(x, str)),
            "employment_type": j.get("employmentType") or "",
            "is_remote": bool(j.get("isRemote")),
            # structured pay lives here, not in the description (needs includeCompensation=true)
            "pay_summary": _ashby_pay(j.get("compensation")),
            "text": j.get("descriptionPlain") or strip_html(j.get("descriptionHtml")),
        })
    return out


def parse_lever(board, payload):
    out = []
    for j in payload if isinstance(payload, list) else []:
        cats = j.get("categories") or {}
        out.append({
            "source": "lever", "board": board, "id": str(j.get("id")),
            "title": j.get("text") or "", "location": cats.get("location") or "",
            "url": j.get("hostedUrl") or "",
            "published_at": _ms_to_iso(j.get("createdAt")),
            "updated_at": None,
            "text": j.get("descriptionPlain") or strip_html(j.get("description")),
        })
    return out


def fetch_board(source, board, get=http_get_json):
    if source == "greenhouse":
        return parse_greenhouse(board, get(GREENHOUSE_BOARD.format(board=board)))
    if source == "ashby":
        return parse_ashby(board, get(ASHBY_BOARD.format(board=board)))
    if source == "lever":
        return parse_lever(board, get(LEVER_BOARD.format(board=board)))
    raise ValueError("unknown source: %s" % source)


# ---- apply-URL parsing (used by the audit) ----
#
# parse_apply_url returns a Link: (source, board, job_id, region). board is None when the
# link is hosted on the company's own site (?gh_jid=123, ?ashby_jid=uuid); the audit then
# guesses board tokens and checks which one exists.

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_PATTERNS = [
    # boards.greenhouse.io/acme/jobs/1, job-boards.greenhouse.io/..., job-boards.eu.greenhouse.io/...
    ("greenhouse", re.compile(r"(?:boards|job-boards)\.(eu\.)?greenhouse\.io/(?!embed/)([^/?#]+)/jobs/(\d+)", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([^/?#]+)/(" + _UUID + ")", re.I)),
    ("lever", re.compile(r"jobs\.(eu\.)?lever\.co/([^/?#]+)/(" + _UUID + ")", re.I)),
]


def _query(url):
    return {k.lower(): v[0] for k, v in parse_qs(urlparse(url).query).items() if v}


def parse_apply_url(url):
    """Return (source, board_or_None, job_id, region) or None if the URL is not a known ATS link."""
    url = (url or "").strip()
    if not url:
        return None
    for source, pat in _PATTERNS:
        m = pat.search(url)
        if m:
            if source == "ashby":
                return "ashby", m.group(1), m.group(2).lower(), None
            region = "eu" if m.group(1) else None
            return source, m.group(2), m.group(3).lower() if source == "lever" else m.group(3), region
    host = (urlparse(url).hostname or "").lower()
    q = _query(url)
    # Greenhouse embed: boards.greenhouse.io/embed/job_app?for=acme&token=123
    if host.endswith("greenhouse.io") and q.get("token", "").isdigit():
        region = "eu" if ".eu." in host else None
        return "greenhouse", q.get("for") or None, q["token"], region
    # Company-hosted pages that embed an ATS job
    if q.get("gh_jid", "").isdigit():
        return "greenhouse", None, q["gh_jid"], None
    if re.fullmatch(_UUID, q.get("ashby_jid", "")):
        return "ashby", None, q["ashby_jid"].lower(), None
    return None


def board_guesses(apply_url, company):
    """Candidate board tokens for a company-hosted link, most likely first."""
    out = []
    host = (urlparse(apply_url or "").hostname or "").lower()
    labels = [l for l in host.split(".") if l not in ("www", "careers", "jobs", "job", "boards", "apply", "work")]
    if len(labels) >= 2:
        out.append(labels[-2])  # careers.mongodb.com -> mongodb
    words = re.findall(r"[a-z0-9]+", (company or "").lower())
    if words:
        out += ["".join(words), words[0], "-".join(words)]
    seen, uniq = set(), []
    for b in out:
        if b and b not in seen:
            seen.add(b)
            uniq.append(b)
    return uniq


class Checker:
    """Liveness checks with a per-run cache, so 30 rows on one Ashby board fetch it once.

    status is 'live', 'closed' or 'unknown'; 'unknown' always comes with a reason. A job is
    only 'closed' when its board is confirmed to exist: a missing board (company moved ATS,
    renamed its token, or we guessed wrong) is 'unknown', never 'closed'.
    """

    def __init__(self, get=None):
        self.get = get or http_get_json
        self._cache = {}

    def _fetch(self, url):
        if url not in self._cache:
            try:
                self._cache[url] = ("ok", self.get(url))
            except NotFound:
                self._cache[url] = ("missing", None)
            except Exception as ex:  # timeouts, 5xx, bad JSON
                self._cache[url] = ("error", "%s: %s" % (type(ex).__name__, ex))
        return self._cache[url]

    @staticmethod
    def _host(source, region):
        if source == "greenhouse":
            return "https://boards-api.eu.greenhouse.io" if region == "eu" else "https://boards-api.greenhouse.io"
        return "https://api.eu.lever.co" if region == "eu" else "https://api.lever.co"

    def board_exists(self, source, board, region=None):
        """True / False / None (could not tell)."""
        if source == "greenhouse":
            url = "%s/v1/boards/%s" % (self._host(source, region), board)
        elif source == "lever":
            url = "%s/v0/postings/%s?mode=json&limit=1" % (self._host(source, region), board)
        else:
            url = ASHBY_BOARD.format(board=board)
        state, body = self._fetch(url)
        if state == "ok":
            # Ashby answers unknown boards with an error body instead of a 404
            return not (isinstance(body, dict) and body.get("success") is False)
        return False if state == "missing" else None

    def status(self, source, board, job_id, region=None):
        """Return (status, published_at, reason)."""
        if source == "ashby":
            state, body = self._fetch(ASHBY_BOARD.format(board=board))
            if state == "error":
                return "unknown", None, "Ashby board fetch failed (%s)" % body
            if state == "missing" or (isinstance(body, dict) and "jobs" not in body):
                return "unknown", None, "Ashby board '%s' not found" % board
            for j in parse_ashby(board, body):
                if j["id"].lower() == job_id.lower():
                    return "live", j["published_at"], ""
            return "closed", None, ""
        if source == "greenhouse":
            url = "%s/v1/boards/%s/jobs/%s" % (self._host(source, region), board, job_id)
        elif source == "lever":
            url = "%s/v0/postings/%s/%s" % (self._host(source, region), board, job_id)
        else:
            return "unknown", None, "unsupported source %s" % source
        state, body = self._fetch(url)
        if state == "ok":
            if source == "greenhouse":
                # first_published only. updated_at moves on every edit and is not a posted date.
                return "live", body.get("first_published"), ""
            return "live", _ms_to_iso(body.get("createdAt")), ""
        if state == "error":
            return "unknown", None, "request failed (%s)" % body
        exists = self.board_exists(source, board, region)
        if exists:
            return "closed", None, ""
        if exists is False:
            return "unknown", None, "%s board '%s' not found" % (source.title(), board)
        return "unknown", None, "job 404 but could not confirm the board exists"

    def check_link(self, link, apply_url="", company="", board_hint=""):
        """Resolve a parsed link (board may be None) and return (status, published_at, reason, board)."""
        source, board, job_id, region = link
        if board:
            return self.status(source, board, job_id, region) + (board,)
        if board_hint:
            return self.status(source, board_hint, job_id, region) + (board_hint,)
        # Guessed boards: only trust 'live'. A 404 on a guessed board may just mean the guess
        # was some other existing board, so it never counts as 'closed'.
        candidates = board_guesses(apply_url, company)
        for b in candidates:
            st, pub, reason = self.status(source, b, job_id, region)
            if st == "live":
                return st, pub, reason, b
        return ("unknown", None, "company-hosted %s link; job not found on guessed boards (%s). "
                "Add a 'board' column to check it." % (source.title(), ", ".join(candidates) or "none"), None)


def fetch_job_status(source, board, job_id, get=http_get_json, region=None):
    """Back-compat wrapper: (status, published_at)."""
    st, pub, _ = Checker(get).status(source, board, job_id, region)
    return st, pub
