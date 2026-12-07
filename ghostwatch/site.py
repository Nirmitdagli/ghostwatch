"""Static HTML report for GitHub Pages: one self-contained index.html, no external assets.

  python -m ghostwatch site --out site/index.html
"""
import html
import re

from .export import board_rows, flagged_rows
from .signals import LIKELY_GHOST, STALE

REPO_URL = "https://github.com/Nirmitdagli/ghostwatch"

_CSS = """
:root { --fg:#1f1e1d; --muted:#6b6862; --bg:#faf9f7; --panel:#fff; --line:#e6e3dd; --bad:#c0392b; --warn:#b7791f; --bar:#d8d3ca; }
@media (prefers-color-scheme: dark) { :root { --fg:#ecebe8; --muted:#a19d96; --bg:#1c1b1a; --panel:#262523; --line:#3a3835; --bad:#e5675a; --warn:#e0a84a; --bar:#4a4743; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }
main { max-width:1100px; margin:0 auto; padding:32px 20px 64px; }
h1 { font:400 30px/1.2 Georgia,"Times New Roman",serif; margin:0 0 8px; }
h2 { font-size:18px; margin:0 0 4px; }
a { color:inherit; }
.lede { font-size:17px; margin:8px 0 4px; max-width:60em; }
.note { color:var(--muted); font-size:13px; margin:4px 0 0; max-width:60em; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin:24px 0; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:18px; }
section.card { margin:0 0 20px; }
.k { color:var(--muted); font-size:13px; margin:0; }
.v { font:400 32px/1.1 Georgia,serif; margin:6px 0 2px; font-variant-numeric:tabular-nums; }
.sub { color:var(--muted); font-size:12px; margin:0; }
table { border-collapse:collapse; width:100%; font-size:13px; }
th, td { text-align:left; padding:7px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
th { color:var(--muted); font-weight:600; white-space:nowrap; }
.num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.wrap { overflow-x:auto; }
.bar { display:flex; height:12px; width:100%; min-width:120px; background:transparent; border-radius:3px; overflow:hidden; }
.bar i { display:block; height:100%; }
.bar .g { background:var(--bad); } .bar .s { background:var(--bar); }
.legend { color:var(--muted); font-size:12px; margin:6px 0 10px; display:flex; gap:16px; }
.sw { display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:6px; vertical-align:-1px; }
.pill { display:inline-block; padding:1px 8px; border-radius:999px; border:1px solid; white-space:nowrap; font-size:12px; }
.pill.g { color:var(--bad); } .pill.s { color:var(--warn); }
.loc { color:var(--muted); font-size:12px; }
.filters { display:flex; flex-wrap:wrap; gap:8px; margin:10px 0; }
select { font:inherit; font-size:13px; padding:5px 8px; border:1px solid var(--line); border-radius:6px; background:var(--panel); color:var(--fg); }
details summary { cursor:pointer; font-weight:600; }
footer { color:var(--muted); font-size:12px; margin-top:32px; }
"""

_JS = """
(function(){
  var b=document.getElementById('f-board'), v=document.getElementById('f-verdict'), c=document.getElementById('f-count');
  function apply(){
    var n=0;
    document.querySelectorAll('#flagged tbody tr').forEach(function(tr){
      var ok=(!b.value||tr.dataset.board===b.value)&&(!v.value||tr.dataset.verdict===v.value);
      tr.hidden=!ok; if(ok) n++;
    });
    c.textContent=n.toLocaleString()+' postings shown';
  }
  b.addEventListener('change',apply); v.addEventListener('change',apply); apply();
})();
"""


def _e(s):
    return html.escape(str(s), quote=True)


def _fmt(n):
    return "{:,}".format(n)


def _link(url, text):
    if re.match(r"^https?://", url or ""):
        return '<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (_e(url), _e(text))
    return _e(text)


def render_site(scored_by_board, snapshot_day, n_days):
    from datetime import date
    boards = board_rows(scored_by_board)
    flagged = flagged_rows(scored_by_board, date.fromisoformat(snapshot_day))
    jobs = sum(b["jobs"] for b in boards)
    ghost = sum(b["likely_ghost"] for b in boards)
    stale = sum(b["stale"] for b in boards)

    top = max([b["ghost_pct"] + b["stale_pct"] for b in boards] + [1.0])
    board_trs = []
    for b in sorted(boards, key=lambda r: -(r["ghost_pct"] + r["stale_pct"])):
        board_trs.append(
            '<tr><td>%s <span class="loc">(%s)</span></td><td class="num">%s</td>'
            '<td class="num">%s <span class="loc">%.1f%%</span></td><td class="num">%s <span class="loc">%.1f%%</span></td>'
            '<td><div class="bar" title="%.1f%% flagged"><i class="g" style="width:%.2f%%"></i><i class="s" style="width:%.2f%%"></i></div></td></tr>'
            % (_e(b["board"]), _e(b["source"]), _fmt(b["jobs"]), _fmt(b["likely_ghost"]), b["ghost_pct"],
               _fmt(b["stale"]), b["stale_pct"], b["ghost_pct"] + b["stale_pct"],
               100 * b["ghost_pct"] / top, 100 * b["stale_pct"] / top))

    flag_trs = []
    for r in flagged:
        g = r["verdict"] == "likely ghost"
        flag_trs.append(
            '<tr data-board="%s" data-verdict="%s"><td class="num">%d</td><td><span class="pill %s">%s</span></td>'
            '<td>%s<div class="loc">%s</div></td><td>%s</td><td class="num">%s</td><td>%s</td></tr>'
            % (_e(r["board"]), _e(r["verdict"]), r["score"], "g" if g else "s", _e(r["verdict"]),
               _link(r["url"], r["title"]), _e(r["location"]), _e(r["board"]),
               "" if r["days_open"] is None else _fmt(r["days_open"]), _e(r["reasons"])))

    board_opts = "".join('<option value="%s">%s</option>' % (_e(b), _e(b))
                         for b in sorted({r["board"] for r in flagged}))
    history = "1 day of snapshots" if n_days == 1 else "%d days of snapshots" % n_days

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ghostwatch: ghost and stale job postings</title>
<meta name="description" content="Daily scan of company job boards for ghost, evergreen and stale postings. Every flag has a plain-English reason.">
<style>%(css)s</style></head>
<body><main>
<header>
  <h1>Ghost and stale job postings, by company board</h1>
  <p class="lede"><b>%(ghost)s</b> of <b>%(jobs)s</b> open postings across <b>%(nboards)s</b> company boards look like ghosts, and <b>%(stale)s</b> more are worth a second look.</p>
  <p class="note">Scanned daily by <a href="%(repo)s">ghostwatch</a> from the companies' own public Greenhouse and Ashby boards. Latest snapshot %(day)s, %(history)s. Repost detection needs history, so ghost counts start low and rise as snapshots build up.</p>
</header>

<div class="tiles">
  <div class="card"><p class="k">Open postings</p><p class="v">%(jobs)s</p><p class="sub">on the latest snapshot</p></div>
  <div class="card"><p class="k">Likely ghost or evergreen</p><p class="v">%(ghost)s</p><p class="sub">score %(lg)d+: talent pool, or reposted 2+ times</p></div>
  <div class="card"><p class="k">Stale, verify</p><p class="v">%(stale)s</p><p class="sub">score %(st)d&ndash;%(lg1)d: open a year+, or weaker signals together</p></div>
  <div class="card"><p class="k">Boards tracked</p><p class="v">%(nboards)s</p><p class="sub">Greenhouse and Ashby</p></div>
</div>

<section class="card" id="boards">
  <h2>Share of each board's postings flagged</h2>
  <div class="legend"><span><i class="sw" style="background:var(--bad)"></i>Likely ghost</span><span><i class="sw" style="background:var(--bar)"></i>Stale, verify</span></div>
  <div class="wrap"><table>
    <thead><tr><th>Board</th><th class="num">Open</th><th class="num">Likely ghost</th><th class="num">Stale</th><th style="width:30%%">Flagged share <span class="loc">(longest bar = highest share)</span></th></tr></thead>
    <tbody>%(board_trs)s</tbody>
  </table></div>
</section>

<section class="card" id="flagged">
  <h2>Flagged postings</h2>
  <p class="note">Copies of one posting in several cities are listed once. Links go to the company's own board.</p>
  <div class="filters">
    <select id="f-board" aria-label="Board"><option value="">All boards</option>%(board_opts)s</select>
    <select id="f-verdict" aria-label="Verdict"><option value="">All verdicts</option><option value="likely ghost">Likely ghost</option><option value="stale, verify">Stale, verify</option></select>
  </div>
  <div class="wrap"><table>
    <thead><tr><th class="num">Score</th><th>Verdict</th><th>Posting</th><th>Board</th><th class="num">Days open</th><th>Why</th></tr></thead>
    <tbody>%(flag_trs)s</tbody>
  </table></div>
  <p class="note" id="f-count">%(nflag)s postings shown</p>
</section>

<section class="card" id="method">
  <details><summary>How postings are scored</summary>
  <table>
    <thead><tr><th>Signal</th><th class="num">Points</th></tr></thead>
    <tbody>
      <tr><td>Open 60 / 90 / 180 / 365+ days (the board's own published date)</td><td class="num">5 / 10 / 15 / 25</td></tr>
      <tr><td>Reposted: disappears and returns under a new id with the same title, location and text</td><td class="num">30 once, 50 twice+</td></tr>
      <tr><td>"Updated" date refreshed while the text is identical</td><td class="num">5 once, 15 twice+</td></tr>
      <tr><td>The posting says it is a talent pool or not a specific vacancy</td><td class="num">50</td></tr>
      <tr><td>Same posting copied to 5+ locations</td><td class="num">10</td></tr>
    </tbody>
  </table>
  <p class="note">%(lg)d+ = likely ghost or evergreen; %(st)d&ndash;%(lg1)d = stale, verify. Age alone never says "ghost": plenty of real roles stay open for months. No ML model; every flag lists its reasons. Code and method: <a href="%(repo)s">%(repo)s</a></p>
  </details>
</section>

<footer>Generated by ghostwatch from public job-board APIs on %(day)s. Not affiliated with any company listed.</footer>
</main>
<script>%(js)s</script>
</body></html>
""" % {"css": _CSS, "js": _JS, "repo": REPO_URL, "day": _e(snapshot_day), "history": history,
       "jobs": _fmt(jobs), "ghost": _fmt(ghost), "stale": _fmt(stale), "nboards": _fmt(len(boards)),
       "lg": LIKELY_GHOST, "st": STALE, "lg1": LIKELY_GHOST - 1, "board_trs": "".join(board_trs),
       "flag_trs": "".join(flag_trs), "board_opts": board_opts, "nflag": _fmt(len(flagged))}
