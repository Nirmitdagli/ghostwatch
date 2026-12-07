"""Synthetic demo data: two invented companies, example.com URLs. No network."""
from datetime import date, timedelta

TODAY = date(2026, 12, 7)
BASE = ("You will build and operate our cloud platform on Kubernetes and Terraform, "
        "own on-call, improve reliability and observability, and work with product teams "
        "to ship features safely to millions of users every day.")


def _job(board, jid, title, loc, published_days_ago, text, updated="2026-11-01T00:00:00Z"):
    pub = (TODAY - timedelta(days=published_days_ago)).isoformat() if published_days_ago is not None else None
    return {"source": "greenhouse", "board": board, "id": jid, "title": title, "location": loc,
            "url": "https://example.com/%s/jobs/%s" % (board, jid), "published_at": pub,
            "updated_at": updated, "text": text}


def history():
    """Returns {(source, board): [(day, {id: job})]} over three weekly snapshots."""
    days = [(TODAY - timedelta(days=d)).isoformat() for d in (14, 7, 0)]
    acme, globex = [], []
    for i, day in enumerate(days):
        a = {}
        # 1. fresh, real role
        a["a1"] = _job("acme", "a1", "Senior Platform Engineer", "Austin, TX", 5, BASE + " Focus on CI/CD.")
        # 2. open 200 days: evergreen-looking but the team really hires all year (deliberate false alarm)
        a["a2"] = _job("acme", "a2", "Site Reliability Engineer", "Remote US", 200, BASE + " Focus on incident response.")
        # 3. reposted under a new id every week, same text
        rid = ["a3", "a3b", "a3c"][i]
        a[rid] = _job("acme", rid, "Staff Infrastructure Engineer", "New York, NY", 2, BASE + " Focus on networking.")
        # 4. talent pool
        a["a4"] = _job("acme", "a4", "Engineering Talent Community", "Anywhere", 40,
                       "Join our talent community to hear about future opportunities.")
        # 5. updated date bumped weekly, text identical, 95 days old
        a["a5"] = _job("acme", "a5", "Cloud Security Engineer", "Seattle, WA", 95, BASE + " Focus on IAM.",
                       updated="2026-11-%02dT00:00:00Z" % (10 + i))
        acme.append((day, a))

        g = {}
        g["g1"] = _job("globex", "g1", "DevOps Engineer", "Dallas, TX", 10, BASE + " Focus on AWS.")
        g["g2"] = _job("globex", "g2", "Backend Engineer", "Remote US", 35, BASE + " Focus on Go services.")
        # 6. same posting copied to 6 cities, 70 days old
        for k, city in enumerate(["Austin", "Denver", "Boston", "Chicago", "Miami", "Phoenix"]):
            gid = "g3%d" % k
            g[gid] = _job("globex", gid, "Support Engineer", city, 70, BASE + " Focus on customers.")
        globex.append((day, g))
    return {("greenhouse", "acme"): acme, ("greenhouse", "globex"): globex}


LABELS = {  # what a human would say about each current posting
    "https://example.com/acme/jobs/a1": "ok",
    "https://example.com/acme/jobs/a2": "ok",          # the false alarm
    "https://example.com/acme/jobs/a3c": "ghost",
    "https://example.com/acme/jobs/a4": "ghost",
    "https://example.com/acme/jobs/a5": "stale",
    "https://example.com/globex/jobs/g1": "ok",
    "https://example.com/globex/jobs/g2": "ok",
    "https://example.com/globex/jobs/g30": "stale",
}

AUDIT_ROWS = [
    {"hc_url": "https://jobsite.example/j/1", "apply_url": "https://job-boards.greenhouse.io/acme/jobs/111",
     "company": "Acme", "title": "Senior Platform Engineer", "hc_posted": "2026-12-05", "label": "ok", "note": ""},
    {"hc_url": "https://jobsite.example/j/2", "apply_url": "https://job-boards.greenhouse.io/acme/jobs/222",
     "company": "Acme", "title": "Site Reliability Engineer", "hc_posted": "2026-12-06", "label": "stale", "note": ""},
    {"hc_url": "https://jobsite.example/j/3", "apply_url": "https://jobs.ashbyhq.com/globex/00000000-0000-0000-0000-000000000333",
     "company": "Globex", "title": "DevOps Engineer", "hc_posted": "2026-12-01", "label": "closed", "note": ""},
    {"hc_url": "https://jobsite.example/j/4", "apply_url": "https://careers.handyman-example.com/apply/9",
     "company": "Initech", "title": "Data Analyst", "hc_posted": "2026-12-06", "label": "fake", "note": ""},
    # company-hosted page embedding a Greenhouse job: board token is guessed from the domain
    {"hc_url": "https://jobsite.example/j/5", "apply_url": "https://careers.initrode.example/open-roles?gh_jid=555",
     "company": "Initrode", "title": "Platform Engineer", "hc_posted": "2026-12-03", "label": "ok", "note": ""},
]


def fake_get(url):
    """Pretend network for the audit demo."""
    from .sources import NotFound
    if "acme/jobs/111" in url:
        return {"id": 111, "first_published": "2026-12-04T00:00:00Z"}
    if "acme/jobs/222" in url:
        return {"id": 222, "first_published": "2026-06-01T00:00:00Z"}
    if "boards/initrode/jobs/555" in url:
        return {"id": 555, "first_published": "2026-12-02T00:00:00Z"}
    if "job-board/globex" in url:
        return {"jobs": []}  # job no longer listed
    raise NotFound(url)
