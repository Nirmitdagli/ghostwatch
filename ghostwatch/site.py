"""Static HTML report for GitHub Pages: one self-contained index.html, no external assets.

  python -m ghostwatch site --out site/index.html

Job-card layout: every flagged posting is a card with the company, title, verdict and the
plain-English reasons, searchable and filterable in the browser with a few lines of vanilla JS.
"""
import html
import json
import re
from datetime import date

from .export import board_rows, flagged_rows
from .signals import LIKELY_GHOST, STALE

REPO_URL = "https://github.com/Nirmitdagli/ghostwatch"
PAGE_SIZE = 24

_PALETTE = ["#e8833a", "#3f8f6b", "#5b6fd6", "#c4527a", "#2f8fb3", "#a8722e", "#7a5bc4", "#d1574a",
            "#4f9a3b", "#b85c9e", "#3a7f8f", "#c08a1e"]

_CSS = """
:root {
  --bg:#fbf7f1; --panel:#ffffff; --fg:#2b2620; --muted:#7a7166; --line:#efe7dc; --soft:#f6efe5;
  --accent:#e8833a; --accent-soft:#fdeee2; --ghost:#d1493f; --ghost-soft:#fde9e6; --stale:#b7791f; --stale-soft:#fbf1dc;
  --ok:#3f8f6b; --shadow:0 1px 2px rgba(60,40,20,.06), 0 6px 20px rgba(60,40,20,.06); --r:16px;
}
@media (prefers-color-scheme: dark) {
  :root { --bg:#1d1a17; --panel:#26221e; --fg:#f2ece4; --muted:#a99f93; --line:#3a332c; --soft:#2f2a24;
          --accent-soft:#3d2a1c; --ghost:#ef7469; --ghost-soft:#3f2421; --stale:#e3a64a; --stale-soft:#3b2f1b;
          --shadow:0 1px 2px rgba(0,0,0,.3), 0 6px 20px rgba(0,0,0,.25); }
}
* { box-sizing:border-box; }
[hidden] { display:none !important; }
html { -webkit-text-size-adjust:100%; }
body { margin:0; background:var(--bg); color:var(--fg);
       font:15px/1.5 ui-rounded,"SF Pro Rounded",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif; }
a { color:inherit; }
.wrap { max-width:1120px; margin:0 auto; padding:0 20px; }
.top { position:sticky; top:0; z-index:5; background:color-mix(in srgb, var(--bg) 88%, transparent);
       backdrop-filter:saturate(1.4) blur(8px); border-bottom:1px solid var(--line); }
.top .wrap { display:flex; align-items:center; justify-content:space-between; height:56px; }
.brand { display:flex; align-items:center; gap:10px; font-weight:800; font-size:18px; letter-spacing:-.01em; text-decoration:none; }
.brand .logo { width:30px; height:30px; border-radius:9px; background:var(--accent); color:#fff; display:grid; place-items:center; font-size:17px; }
.toplinks a { color:var(--muted); text-decoration:none; font-size:14px; margin-left:18px; }
.toplinks a:hover { color:var(--fg); }
@media (max-width:640px) { .toplinks a:not(:last-child) { display:none; } }

.hero { padding:44px 0 8px; }
.hero h1 { font-size:clamp(28px, 4.5vw, 42px); line-height:1.1; letter-spacing:-.025em; margin:0 0 12px; font-weight:800; }
.hero h1 em { font-style:normal; color:var(--accent); }
.hero p { color:var(--muted); font-size:17px; max-width:44em; margin:0; }
.updated { display:inline-flex; align-items:center; gap:8px; margin-top:16px; font-size:13px; color:var(--muted);
           background:var(--panel); border:1px solid var(--line); border-radius:999px; padding:5px 12px; }
.dot { width:8px; height:8px; border-radius:50%; background:var(--ok); box-shadow:0 0 0 3px color-mix(in srgb, var(--ok) 25%, transparent); }

.stats { display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:12px; margin:28px 0 8px; }
.stat { background:var(--panel); border:1px solid var(--line); border-radius:var(--r); padding:16px 18px; box-shadow:var(--shadow); }
.stat b { display:block; font-size:30px; line-height:1.1; letter-spacing:-.02em; font-variant-numeric:tabular-nums; }
.stat span { color:var(--muted); font-size:13px; }
.stat.ghost b { color:var(--ghost); } .stat.stale b { color:var(--stale); }

h2 { font-size:20px; letter-spacing:-.01em; margin:40px 0 4px; }
.sub { color:var(--muted); font-size:14px; margin:0 0 16px; }

.companies { display:grid; grid-template-columns:repeat(auto-fill, minmax(250px, 1fr)); gap:10px; }
.co { background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:12px 14px; display:grid;
      grid-template-columns:36px 1fr auto; gap:4px 12px; align-items:center; cursor:pointer; text-align:left;
      font:inherit; color:inherit; transition:border-color .15s, transform .15s; }
.co:hover { border-color:var(--accent); }
.co[aria-pressed="true"] { border-color:var(--accent); background:var(--accent-soft); }
.co .name { font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.co .pct { font-weight:700; font-variant-numeric:tabular-nums; }
.co .meta { grid-column:2 / 4; color:var(--muted); font-size:12px; }
.co .bar { grid-column:2 / 4; height:6px; border-radius:6px; background:var(--soft); overflow:hidden; display:flex; }
.co .bar i { display:block; height:100%; } .co .bar .g { background:var(--ghost); } .co .bar .s { background:var(--stale); opacity:.55; }
.av { width:36px; height:36px; border-radius:10px; color:#fff; display:grid; place-items:center; font-weight:800; font-size:15px; grid-row:1 / 4; }

.controls { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:8px 0 16px; }
.search { flex:1 1 260px; display:flex; align-items:center; gap:8px; background:var(--panel); border:1px solid var(--line);
          border-radius:999px; padding:0 14px; height:42px; box-shadow:var(--shadow); }
.search input { border:0; outline:0; background:transparent; color:var(--fg); font:inherit; width:100%; }
.chip { border:1px solid var(--line); background:var(--panel); color:var(--fg); border-radius:999px; padding:0 14px; height:36px;
        font:inherit; font-size:14px; cursor:pointer; white-space:nowrap; }
.chip[aria-pressed="true"] { background:var(--fg); color:var(--bg); border-color:var(--fg); }
select.chip { padding-right:10px; }
.count { color:var(--muted); font-size:13px; margin-left:auto; }

.jobs { display:grid; grid-template-columns:repeat(auto-fill, minmax(320px, 1fr)); gap:14px; }
.job { background:var(--panel); border:1px solid var(--line); border-radius:var(--r); padding:16px; box-shadow:var(--shadow);
       display:flex; flex-direction:column; gap:10px; transition:transform .15s, box-shadow .15s; }
@media (prefers-reduced-motion: no-preference) { .job:hover { transform:translateY(-2px); } }
.job header { display:flex; gap:12px; align-items:flex-start; }
.job .co-name { font-size:13px; color:var(--muted); font-weight:600; }
.job h3 { margin:1px 0 0; font-size:16px; line-height:1.3; letter-spacing:-.01em; }
.tags { display:flex; flex-wrap:wrap; gap:6px; }
.tag { font-size:12px; border-radius:999px; padding:3px 10px; background:var(--soft); color:var(--muted); white-space:nowrap; }
.tag.ghost { background:var(--ghost-soft); color:var(--ghost); font-weight:700; }
.tag.stale { background:var(--stale-soft); color:var(--stale); font-weight:700; }
.why { margin:0; padding:0; list-style:none; display:flex; flex-direction:column; gap:4px; font-size:13px; }
.why li { display:flex; justify-content:space-between; gap:12px; }
.why li span:last-child { color:var(--muted); font-variant-numeric:tabular-nums; white-space:nowrap; }
.job footer { margin-top:auto; display:flex; align-items:center; justify-content:space-between; padding-top:10px; border-top:1px dashed var(--line); }
.score { font-size:13px; color:var(--muted); } .score b { color:var(--fg); font-size:15px; }
.view { font-size:13px; font-weight:700; text-decoration:none; color:var(--accent); }
.view:hover { text-decoration:underline; }
.more { display:block; margin:20px auto 0; }
.empty { text-align:center; color:var(--muted); padding:40px 0; }

.how { display:grid; grid-template-columns:repeat(auto-fit, minmax(230px, 1fr)); gap:12px; }
.how div { background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:14px 16px; }
.how b { display:block; margin-bottom:2px; } .how span { color:var(--muted); font-size:13px; }
.how .pts { float:right; font-size:12px; font-weight:700; color:var(--accent); background:var(--accent-soft); border-radius:999px; padding:2px 8px; }
footer.site { color:var(--muted); font-size:13px; padding:40px 0 56px; }
"""

_JS = """
(function(){
  var cards=[].slice.call(document.querySelectorAll('.job')), more=document.getElementById('more'),
      q=document.getElementById('q'), sort=document.getElementById('sort'), count=document.getElementById('count'),
      empty=document.getElementById('empty'), grid=document.getElementById('jobs'),
      state={verdict:'', company:'', limit:%(page)d};
  function setPressed(sel, attr, val){ document.querySelectorAll(sel).forEach(function(b){ b.setAttribute('aria-pressed', String(b.dataset[attr]===val)); }); }
  function apply(){
    var term=(q.value||'').trim().toLowerCase(), key=sort.value;
    cards.sort(function(a,b){ return (+b.dataset[key]) - (+a.dataset[key]) || (+b.dataset.score) - (+a.dataset.score); });
    cards.forEach(function(c){ grid.appendChild(c); });
    var shown=0, total=0;
    cards.forEach(function(c){
      var ok=(!state.verdict||c.dataset.verdict===state.verdict)&&(!state.company||c.dataset.company===state.company)
             &&(!term||c.dataset.text.indexOf(term)>=0);
      if(ok) total++;
      c.hidden=!(ok && shown<state.limit); if(!c.hidden) shown++;
    });
    count.textContent=total.toLocaleString()+(total===1?' posting':' postings');
    more.hidden=shown>=total; empty.hidden=total>0;
  }
  document.querySelectorAll('[data-verdict-chip]').forEach(function(b){ b.addEventListener('click', function(){
    state.verdict=b.dataset.verdictChip; state.limit=%(page)d; setPressed('[data-verdict-chip]','verdictChip',state.verdict); apply(); }); });
  document.querySelectorAll('.co').forEach(function(b){ b.addEventListener('click', function(){
    state.company = state.company===b.dataset.company ? '' : b.dataset.company; state.limit=%(page)d;
    setPressed('.co','company',state.company); apply();
    if(state.company) document.getElementById('postings').scrollIntoView({behavior:'smooth'}); }); });
  q.addEventListener('input', function(){ state.limit=%(page)d; apply(); });
  sort.addEventListener('change', apply);
  more.addEventListener('click', function(){ state.limit+=%(page)d; apply(); });
  apply();
})();
"""


def _e(s):
    return html.escape(str(s), quote=True)


def _fmt(n):
    return "{:,}".format(n)


def _initials(name):
    words = re.findall(r"[^\W_]+", name)  # unicode-aware: "Schrödinger" is one word
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return (name[:2] or "?").upper() if len(name) <= 3 else name[0].upper()


def _color(board, order):
    return _PALETTE[order.get(board, 0) % len(_PALETTE)]


def _display(board, names):
    return names.get(board) or board.replace("-", " ").title()


def _reason_parts(reason):
    """'open 517 days (published date) +25' -> ('Open 517 days (published date)', '+25')."""
    m = re.match(r"^(.*?)\s*(\+\d+)$", reason)
    text, pts = (m.group(1), m.group(2)) if m else (reason, "")
    return text[:1].upper() + text[1:], pts


def render_site(scored_by_board, snapshot_day, n_days, names=None):
    names = names or {}
    boards = board_rows(scored_by_board)
    flagged = flagged_rows(scored_by_board, date.fromisoformat(snapshot_day))
    order = {b["board"]: i for i, b in enumerate(sorted(boards, key=lambda r: r["board"]))}
    jobs = sum(b["jobs"] for b in boards)
    ghost = sum(b["likely_ghost"] for b in boards)
    stale = sum(b["stale"] for b in boards)
    flagged_share = 100.0 * (ghost + stale) / jobs if jobs else 0.0

    co_cards = []
    top = max([b["ghost_pct"] + b["stale_pct"] for b in boards] + [1.0])
    for b in sorted(boards, key=lambda r: (-(r["ghost_pct"] + r["stale_pct"]), r["board"])):
        name = _display(b["board"], names)
        share = b["ghost_pct"] + b["stale_pct"]
        co_cards.append(
            '<button class="co" type="button" data-company="%s" aria-pressed="false" title="Show %s postings">'
            '<span class="av" style="background:%s">%s</span><span class="name">%s</span><span class="pct">%.1f%%</span>'
            '<span class="bar"><i class="g" style="width:%.2f%%"></i><i class="s" style="width:%.2f%%"></i></span>'
            '<span class="meta">%s open &middot; %s ghost &middot; %s stale</span></button>'
            % (_e(b["board"]), _e(name), _color(b["board"], order), _e(_initials(name)), _e(name), share,
               100 * b["ghost_pct"] / top, 100 * b["stale_pct"] / top,
               _fmt(b["jobs"]), _fmt(b["likely_ghost"]), _fmt(b["stale"])))

    job_cards = []
    for r in flagged:
        name = _display(r["board"], names)
        g = r["verdict"] == "likely ghost"
        reasons = "".join('<li><span>%s</span><span>%s</span></li>' % tuple(map(_e, _reason_parts(x)))
                          for x in r["reasons"].split("; ") if x)
        view = ('<a class="view" href="%s" target="_blank" rel="noopener noreferrer">View on %s &rarr;</a>'
                % (_e(r["url"]), _e(name))) if re.match(r"^https?://", r["url"] or "") else ""
        days = r["days_open"] if r["days_open"] is not None else 0
        tags = ['<span class="tag %s">%s</span>' % ("ghost" if g else "stale", "Likely ghost" if g else "Stale, verify")]
        if r["location"]:
            tags.append('<span class="tag">%s</span>' % _e(r["location"]))
        if r["days_open"] is not None:
            tags.append('<span class="tag">Open %s days</span>' % _fmt(r["days_open"]))
        text = " ".join([name, r["board"], r["title"], r["location"], r["reasons"]]).lower()
        job_cards.append(
            '<article class="job" data-verdict="%s" data-company="%s" data-score="%d" data-days="%d" data-text="%s">'
            '<header><span class="av" style="background:%s">%s</span><div><div class="co-name">%s</div><h3>%s</h3></div></header>'
            '<div class="tags">%s</div><ul class="why">%s</ul>'
            '<footer><span class="score">Score <b>%d</b></span>%s</footer></article>'
            % (_e(r["verdict"]), _e(r["board"]), r["score"], days, _e(text),
               _color(r["board"], order), _e(_initials(name)), _e(name), _e(r["title"]),
               "".join(tags), reasons, r["score"], view))

    history = "first day of snapshots" if n_days == 1 else "%d days of snapshots" % n_days
    ld = json.dumps({"@context": "https://schema.org", "@type": "Dataset", "name": "ghostwatch job-board scan",
                     "dateModified": snapshot_day, "url": "https://nirmitdagli.github.io/ghostwatch/"})

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ghostwatch &middot; which job postings are real?</title>
<meta name="description" content="A daily scan of company job boards for ghost, evergreen and stale postings. Every flag explains itself.">
<meta property="og:title" content="ghostwatch: which job postings are real?">
<meta property="og:description" content="%(ghost)s likely ghosts and %(stale)s stale postings across %(nboards)s company boards, rescanned daily.">
<link rel="icon" href="data:image/svg+xml,%%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%%3E%%3Ctext y='.9em' font-size='90'%%3E%%F0%%9F%%91%%BB%%3C/text%%3E%%3C/svg%%3E">
<script type="application/ld+json">%(ld)s</script>
<style>%(css)s</style></head>
<body>
<div class="top"><div class="wrap">
  <a class="brand" href="#"><span class="logo" aria-hidden="true">&#128123;</span>ghostwatch</a>
  <nav class="toplinks"><a href="#companies">Companies</a><a href="#postings">Postings</a><a href="#how">How it works</a><a href="%(repo)s">GitHub</a></nav>
</div></div>

<main class="wrap">
  <section class="hero">
    <h1>Which job postings are <em>actually real?</em></h1>
    <p>ghostwatch reads company job boards every day and flags postings that look like ghosts: talent pools posing as jobs, roles reposted again and again, listings open for over a year. Every flag says why.</p>
    <span class="updated"><span class="dot" aria-hidden="true"></span>Updated %(day)s &middot; %(history)s</span>
  </section>

  <section class="stats" aria-label="Summary">
    <div class="stat"><b>%(jobs)s</b><span>open postings scanned</span></div>
    <div class="stat ghost"><b>%(ghost)s</b><span>likely ghost or evergreen</span></div>
    <div class="stat stale"><b>%(stale)s</b><span>stale, worth verifying</span></div>
    <div class="stat"><b>%(share).1f%%</b><span>of postings flagged</span></div>
  </section>

  <h2 id="companies">Companies</h2>
  <p class="sub">Share of each company's open postings flagged. Tap one to see its postings.</p>
  <div class="companies">%(co_cards)s</div>

  <h2 id="postings">Flagged postings</h2>
  <p class="sub">Copies of one posting across cities are shown once. Links go to the company's own board.</p>
  <div class="controls">
    <label class="search"><span aria-hidden="true">&#128269;</span><input id="q" type="search" placeholder="Search title, company, location" aria-label="Search postings"></label>
    <button class="chip" type="button" data-verdict-chip="" aria-pressed="true">All</button>
    <button class="chip" type="button" data-verdict-chip="likely ghost" aria-pressed="false">Likely ghost</button>
    <button class="chip" type="button" data-verdict-chip="stale, verify" aria-pressed="false">Stale</button>
    <select id="sort" class="chip" aria-label="Sort"><option value="score">Highest score</option><option value="days">Open longest</option></select>
    <span class="count" id="count">%(nflag)s postings</span>
  </div>
  <div class="jobs" id="jobs">%(job_cards)s</div>
  <p class="empty" id="empty" hidden>No postings match. Try another search or filter.</p>
  <button class="chip more" id="more" type="button">Show more</button>

  <h2 id="how">How a posting gets flagged</h2>
  <p class="sub">Points add up. %(lg)d+ is a likely ghost; %(st)d&ndash;%(lg1)d is stale and worth verifying. Age alone never makes a ghost: plenty of real roles stay open for months.</p>
  <div class="how">
    <div><span class="pts">+50</span><b>Talent pool</b><span>The posting says it is not a specific vacancy, or invites you to join a talent community.</span></div>
    <div><span class="pts">+30 / +50</span><b>Reposted</b><span>Disappears and comes back under a new id with the same title, location and text. Once, or twice and more.</span></div>
    <div><span class="pts">+5 to +25</span><b>Open a long time</b><span>60, 90, 180 or 365+ days since the board's own published date.</span></div>
    <div><span class="pts">+5 / +15</span><b>Fake freshness</b><span>The "updated" date moves while the text stays identical.</span></div>
    <div><span class="pts">+10</span><b>Copied everywhere</b><span>The same posting listed in five or more locations.</span></div>
  </div>

  <footer class="site">Built by Nirmit Dagli with <a href="%(repo)s">ghostwatch</a>, from public Greenhouse and Ashby job-board APIs. Scan of %(day)s. No ML model; rules are in the code. Not affiliated with any company listed.</footer>
</main>
<script>%(js)s</script>
</body></html>
""" % {"css": _CSS, "js": _JS % {"page": PAGE_SIZE}, "repo": REPO_URL, "day": _e(snapshot_day), "history": history,
       "jobs": _fmt(jobs), "ghost": _fmt(ghost), "stale": _fmt(stale), "nboards": _fmt(len(boards)),
       "share": flagged_share, "lg": LIKELY_GHOST, "st": STALE, "lg1": LIKELY_GHOST - 1, "ld": ld,
       "co_cards": "".join(co_cards), "job_cards": "".join(job_cards), "nflag": _fmt(len(flagged))}
