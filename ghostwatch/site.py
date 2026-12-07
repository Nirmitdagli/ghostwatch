"""Static HTML report for GitHub Pages: one self-contained index.html, no external assets.

  python -m ghostwatch site --out site/index.html

Every number on the page comes from the scored snapshot. Findings at the top are written from the
data each run, each flagged posting shows its score as coloured segments (one per signal) and its
age against the company's typical posting, and pay transparency has its own section.
"""
import html
import json
import re
from datetime import date

from .export import board_rows, flagged_rows
from .signals import LIKELY_GHOST, STALE

REPO_URL = "https://github.com/Nirmitdagli/ghostwatch"
SITE_URL = "https://nirmitdagli.github.io/ghostwatch/"
PAGE_SIZE = 24

SIGNALS = [  # key, label, colour var, points text, explanation
    ("talent", "Talent pool", "--s-talent", "+50", "The posting says it is a talent pool or not a specific vacancy."),
    ("repost", "Reposted", "--s-repost", "+30 / +50",
     "Taken down and reposted under a new id with the same title, place and text. Needs a few days of history."),
    ("bumped", "Bumped", "--s-bumped", "+15",
     "Edited this week although open 120+ days, on a board that only edits a few postings a week."),
    ("refreshed", "Fake freshness", "--s-refreshed", "+5 / +15", "The 'updated' date moved while the text stayed identical."),
    ("age", "Old for the company", "--s-age", "0 to 49",
     "10·log2(days ÷ median) + 10·log2(days ÷ 180), where median is the company's or its team's, whichever is "
     "higher, bent onto a smooth curve that never reaches 50. Age alone is never a ghost."),
    ("twin", "Newer copy open", "--s-twin", "+10",
     "The company opened the same role in the same place 90+ days later and left this one up."),
    ("copies", "Copied everywhere", "--s-copies", "+10", "The same posting is listed in five or more locations."),
]
SIGNAL_VAR = {k: v for k, _, v, _, _ in SIGNALS}

_AVATARS = ["#7c6cf0", "#2fae86", "#e0714a", "#3b94d9", "#c9568f", "#b8892d", "#5b8def", "#d65a5a",
            "#4fa36b", "#9a5fd0", "#2f9aa8", "#c77a2a"]

_ICON = ('<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 3C9.9 3 5 7.9 5 14v13.2c0 .9 1 1.4 1.7.8l2.6-2.2'
         ' 2.6 2.2c.4.3.9.3 1.3 0L16 25.8l2.8 2.2c.4.3.9.3 1.3 0l2.6-2.2 2.6 2.2c.7.6 1.7.1 1.7-.8V14C27 7.9 22.1 3 16 3z"'
         ' fill="currentColor"/><circle cx="12" cy="14" r="2.3" fill="var(--bg)"/><circle cx="20" cy="14" r="2.3"'
         ' fill="var(--bg)"/></svg>')

_CSS = """
:root {
  --bg:#0c0f14; --bg2:#11161d; --panel:#151b23; --panel2:#1b222c; --line:#232c38; --fg:#e8edf3; --muted:#8a96a6;
  --dim:#5d6878; --accent:#6ef2c4; --accent-ink:#06261b; --ghost:#ff6b6b; --ever:#c49bff; --stale:#ffc65c; --okc:#6ef2c4;
  --s-talent:#ff6b6b; --s-repost:#ff7ab6; --s-bumped:#ffb057; --s-refreshed:#ffd866; --s-age:#8f9bff; --s-copies:#5fd0ff; --s-twin:#b6f36e;
  --mono: ui-monospace,"SF Mono","JetBrains Mono",Menlo,Consolas,monospace;
  --sans: Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  --r:14px;
}
@media (prefers-color-scheme: light) {
  :root { --bg:#f5f7fa; --bg2:#eef1f5; --panel:#ffffff; --panel2:#f3f5f8; --line:#e1e6ec; --fg:#121821; --muted:#5a6676;
          --dim:#8794a5; --accent:#0d9f74; --accent-ink:#ffffff; --ghost:#d93f3f; --ever:#8a4fe0; --stale:#b97a00; --okc:#0d9f74;
          --s-talent:#e04848; --s-repost:#d6478f; --s-bumped:#e08516; --s-refreshed:#c9a100; --s-age:#5563e0; --s-copies:#1b95c9; --s-twin:#5e9e12; }
}
* { box-sizing:border-box; }
[hidden] { display:none !important; }
html { -webkit-text-size-adjust:100%; scroll-padding-top:70px; }
body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.55 var(--sans); }
a { color:inherit; }
.mono { font-family:var(--mono); font-variant-numeric:tabular-nums; }
.wrap { max-width:1180px; margin:0 auto; padding:0 20px; }
.eyebrow { font:600 11px/1 var(--mono); letter-spacing:.14em; text-transform:uppercase; color:var(--muted); }

.top { position:sticky; top:0; z-index:10; background:color-mix(in srgb, var(--bg) 82%, transparent);
       backdrop-filter:blur(10px); border-bottom:1px solid var(--line); }
.top .wrap { display:flex; align-items:center; justify-content:space-between; height:58px; }
.brand { display:flex; align-items:center; gap:10px; text-decoration:none; font:800 17px/1 var(--sans); letter-spacing:-.02em; }
.brand svg { width:26px; height:26px; color:var(--accent); }
.brand small { font:500 11px/1 var(--mono); color:var(--muted); letter-spacing:.06em; margin-left:2px; }
.nav a { color:var(--muted); text-decoration:none; font-size:14px; margin-left:20px; }
.nav a:hover { color:var(--fg); }
@media (max-width:720px) { .nav a:not(:last-child) { display:none; } }

.hero { padding:56px 0 18px; position:relative; }
.hero::before { content:""; position:absolute; inset:-40px -20px auto; height:360px; pointer-events:none; z-index:-1;
  background:radial-gradient(600px 220px at 18% 30%, color-mix(in srgb, var(--accent) 16%, transparent), transparent 70%),
             radial-gradient(520px 200px at 82% 10%, color-mix(in srgb, var(--s-age) 14%, transparent), transparent 70%); }
.hero h1 { font:800 clamp(30px, 5vw, 54px)/1.04 var(--sans); letter-spacing:-.035em; margin:14px 0 16px; max-width:17em; }
.hero h1 .n { font-variant-numeric:tabular-nums; }
.hero h1 .g { color:var(--ghost); } .hero h1 .e { color:var(--ever); } .hero h1 .s { color:var(--stale); }
.hero p { color:var(--muted); font-size:17px; max-width:46em; margin:0; }
.live { display:inline-flex; align-items:center; gap:8px; }
.live i { width:8px; height:8px; border-radius:50%; background:var(--accent); box-shadow:0 0 0 0 var(--accent); }
@media (prefers-reduced-motion: no-preference) {
  .live i { animation:pulse 2.4s infinite; }
  @keyframes pulse { 0% { box-shadow:0 0 0 0 color-mix(in srgb, var(--accent) 60%, transparent); }
                     70% { box-shadow:0 0 0 8px transparent; } 100% { box-shadow:0 0 0 0 transparent; } }
}

.readout { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:1px; margin:30px 0 0;
           background:var(--line); border:1px solid var(--line); border-radius:var(--r); overflow:hidden; }
.readout div { background:var(--panel); padding:16px 18px; }
.readout b { display:block; font:700 30px/1.1 var(--mono); letter-spacing:-.03em; margin-top:8px; }
.readout .g b { color:var(--ghost); } .readout .e b { color:var(--ever); } .readout .s b { color:var(--stale); } .readout .a b { color:var(--accent); }
.readout span.sub { display:block; color:var(--muted); font-size:12px; margin-top:4px; }

section { margin-top:56px; }
.sh { display:flex; align-items:baseline; justify-content:space-between; gap:16px; flex-wrap:wrap; margin-bottom:16px; }
.sh h2 { font:750 24px/1.2 var(--sans); letter-spacing:-.02em; margin:6px 0 0; }
.sh p { color:var(--muted); margin:6px 0 0; font-size:14px; max-width:46em; }

.findings { display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:12px; }
.finding { background:var(--panel); border:1px solid var(--line); border-radius:var(--r); padding:16px 18px;
           border-left:3px solid var(--c, var(--accent)); }
.finding .eyebrow { color:var(--c, var(--accent)); }
.finding p { margin:8px 0 0; font-size:15px; }
.finding p b { font-family:var(--mono); font-weight:700; }
.finding small { display:block; color:var(--muted); margin-top:6px; font-size:12px; }

.cos { display:grid; grid-template-columns:repeat(auto-fill, minmax(270px, 1fr)); gap:10px; }
.co { all:unset; box-sizing:border-box; cursor:pointer; background:var(--panel); border:1px solid var(--line);
      border-radius:var(--r); padding:14px 16px; display:grid; grid-template-columns:38px 1fr auto; gap:2px 12px; align-items:center; }
.co:hover { border-color:var(--dim); }
.co:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.co[aria-pressed="true"] { border-color:var(--accent); box-shadow:inset 0 0 0 1px var(--accent); }
.co .nm { font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.co .pc { font:700 15px/1 var(--mono); }
.co .mt { grid-column:2 / 4; color:var(--muted); font:12px/1.4 var(--mono); }
.co .stack { grid-column:2 / 4; height:6px; border-radius:6px; background:var(--panel2); display:flex; overflow:hidden; margin:6px 0 4px; }
.stack i { display:block; height:100%; } .stack .g { background:var(--ghost); } .stack .e { background:var(--ever); } .stack .s { background:var(--stale); }
.av { width:38px; height:38px; border-radius:11px; color:#fff; display:grid; place-items:center; font:800 14px/1 var(--sans);
      letter-spacing:-.02em; grid-row:1 / 4; }

.toolbar { position:sticky; top:58px; z-index:5; background:var(--bg); padding:10px 0; display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.search { flex:1 1 260px; display:flex; align-items:center; gap:10px; background:var(--panel); border:1px solid var(--line);
          border-radius:10px; padding:0 12px; height:40px; }
.search:focus-within { border-color:var(--accent); }
.search input { all:unset; width:100%; font-size:14px; color:var(--fg); }
.search kbd { font:11px var(--mono); color:var(--dim); border:1px solid var(--line); border-radius:5px; padding:1px 5px; }
.chip { all:unset; box-sizing:border-box; cursor:pointer; height:34px; padding:0 12px; border-radius:999px; border:1px solid var(--line);
        background:var(--panel); font-size:13px; display:inline-flex; align-items:center; gap:7px; white-space:nowrap; }
.chip:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.chip i { width:8px; height:8px; border-radius:2px; background:var(--c); }
.chip[aria-pressed="true"] { background:var(--fg); color:var(--bg); border-color:var(--fg); }
select.chip { padding-right:30px; appearance:none; background-image:linear-gradient(45deg, transparent 50%, var(--muted) 50%),
  linear-gradient(135deg, var(--muted) 50%, transparent 50%); background-position:calc(100% - 15px) 15px, calc(100% - 10px) 15px;
  background-size:5px 5px; background-repeat:no-repeat; }
.count { margin-left:auto; color:var(--muted); font:12px var(--mono); }

.jobs { display:grid; grid-template-columns:repeat(auto-fill, minmax(340px, 1fr)); gap:12px; }
@media (max-width:400px) { .jobs { grid-template-columns:1fr; } }
.job { background:var(--panel); border:1px solid var(--line); border-radius:var(--r); padding:16px 16px 14px; display:flex; flex-direction:column; gap:12px; min-width:0; }
.job:hover { border-color:var(--dim); }
.jh { display:flex; gap:12px; align-items:flex-start; }
.jh .av { grid-row:auto; flex:none; width:34px; height:34px; border-radius:10px; font-size:13px; }
.jh .who { color:var(--muted); font-size:12.5px; }
.jh h3 { margin:2px 0 0; font:650 16px/1.3 var(--sans); letter-spacing:-.01em; }
.jh h3 a { text-decoration:none; } .jh h3 a:hover { text-decoration:underline; text-decoration-color:var(--dim); }
.sc { margin-left:auto; text-align:right; flex:none; }
.sc b { display:block; font:700 26px/1 var(--mono); letter-spacing:-.04em; }
.sc span { font:600 10px/1 var(--mono); letter-spacing:.12em; text-transform:uppercase; }
.sc.g b, .sc.g span { color:var(--ghost); } .sc.e b, .sc.e span { color:var(--ever); } .sc.s b, .sc.s span { color:var(--stale); }

.meter { position:relative; height:10px; border-radius:5px; background:var(--panel2); display:flex; overflow:visible; }
.meter i { display:block; height:100%; background:var(--c); }
.meter i:first-child { border-radius:5px 0 0 5px; }
.meter .t { position:absolute; top:-3px; bottom:-3px; width:1px; background:var(--dim); }
.meter .t::after { content:attr(data-l); position:absolute; top:15px; left:-8px; font:10px var(--mono); color:var(--dim); }
.meterwrap { padding-bottom:12px; }

.life { font:12px/1.4 var(--mono); color:var(--muted); }
.life .bar { position:relative; height:4px; background:var(--panel2); border-radius:4px; margin:6px 0 4px; }
.life .bar i { position:absolute; left:0; top:0; bottom:0; border-radius:4px; background:var(--s-age); }
.life .bar u { position:absolute; top:-4px; width:2px; height:12px; background:var(--fg); border-radius:1px; }
.life .lbl { display:flex; justify-content:space-between; gap:8px; }

.why { list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:7px; }
.why li { display:grid; grid-template-columns:10px 1fr auto; gap:9px; font-size:13px; line-height:1.4; align-items:baseline; }
.why li i { width:8px; height:8px; border-radius:2px; background:var(--c); transform:translateY(-1px); }
.why li b { font-weight:650; }
.why li span.p { font:12px var(--mono); color:var(--muted); }
.tags { display:flex; flex-wrap:wrap; gap:6px; }
.tag { font-size:12px; border-radius:6px; padding:3px 8px; background:var(--panel2); color:var(--muted); }
.tag.payok { color:var(--okc); } .tag.paybad { color:var(--ghost); }
.jf { margin-top:auto; display:flex; justify-content:space-between; align-items:center; border-top:1px solid var(--line); padding-top:10px; }
.jf a { font-size:13px; font-weight:650; color:var(--accent); text-decoration:none; } .jf a:hover { text-decoration:underline; }
.jf span { font:11px var(--mono); color:var(--dim); }
.more { display:flex; margin:18px auto 0; }
.empty { text-align:center; color:var(--muted); padding:40px 0; }

table.pay { width:100%; border-collapse:collapse; font-size:14px; }
.pay th, .pay td { text-align:left; padding:10px 12px; border-bottom:1px solid var(--line); vertical-align:middle; }
.pay tr:last-child td { border-bottom:0; }
.pay th { font:600 11px var(--mono); letter-spacing:.1em; text-transform:uppercase; color:var(--muted); }
.pay td.n { font-family:var(--mono); text-align:right; white-space:nowrap; }
.pay .ring { --p:0; width:28px; height:28px; border-radius:50%; display:inline-block; vertical-align:middle; margin-right:10px;
             background:conic-gradient(var(--okc) calc(var(--p) * 1%), var(--panel2) 0);
             -webkit-mask:radial-gradient(circle 9px, transparent 98%, #000 100%); mask:radial-gradient(circle 9px, transparent 98%, #000 100%); }
.pay .low td.n:last-child { color:var(--ghost); }
.card { background:var(--panel); border:1px solid var(--line); border-radius:var(--r); padding:6px; overflow-x:auto; }
details.gaps { margin-top:12px; }
details.gaps summary { cursor:pointer; color:var(--muted); font-size:14px; }
.gaplist { list-style:none; padding:0; margin:10px 0 0; display:grid; grid-template-columns:repeat(auto-fill, minmax(300px, 1fr)); gap:8px; }
.gaplist li { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:10px 12px; font-size:13px; }
.gaplist li span { color:var(--muted); display:block; font-size:12px; }

.how { display:grid; grid-template-columns:repeat(auto-fit, minmax(250px, 1fr)); gap:10px; }
.how div { background:var(--panel); border:1px solid var(--line); border-radius:var(--r); padding:14px 16px; }
.how b { display:flex; align-items:center; gap:8px; } .how b i { width:10px; height:10px; border-radius:3px; background:var(--c); }
.how b em { margin-left:auto; font:600 12px var(--mono); font-style:normal; color:var(--muted); }
.how p { color:var(--muted); font-size:13px; margin:6px 0 0; }
.note { color:var(--muted); font-size:13px; margin-top:14px; max-width:60em; }
footer.site { margin-top:64px; padding:28px 0 56px; border-top:1px solid var(--line); color:var(--muted); font-size:13px;
              display:flex; flex-wrap:wrap; gap:8px 24px; justify-content:space-between; }
"""

_JS = """
(function(){
  var PAGE={{PAGE}}, grid=document.getElementById('jobs'), cards=[].slice.call(grid.querySelectorAll('.job')),
      q=document.getElementById('q'), sort=document.getElementById('sort'), count=document.getElementById('count'),
      more=document.getElementById('more'), empty=document.getElementById('empty'),
      st={sig:'', co:'', v:'', limit:PAGE};
  function pressed(sel, attr, v){ document.querySelectorAll(sel).forEach(function(b){ b.setAttribute('aria-pressed', String(b.dataset[attr]===v)); }); }
  function apply(){
    var term=(q.value||'').trim().toLowerCase(), key=sort.value, n=0, shown=0;
    cards.sort(function(a,b){ return (+b.dataset[key])-(+a.dataset[key]) || (+b.dataset.score)-(+a.dataset.score) || (+b.dataset.days)-(+a.dataset.days); });
    cards.forEach(function(c){ grid.appendChild(c); });
    cards.forEach(function(c){
      var ok=(!st.v || c.dataset.verdict===st.v) && (!st.sig || (' '+c.dataset.sigs+' ').indexOf(' '+st.sig+' ')>=0) && (!st.co || c.dataset.co===st.co) && (!term || c.dataset.text.indexOf(term)>=0);
      if(ok) n++; c.hidden=!(ok && shown<st.limit); if(!c.hidden) shown++;
    });
    count.textContent=n.toLocaleString()+(n===1?' posting':' postings');
    more.hidden=shown>=n; empty.hidden=n>0;
  }
  document.querySelectorAll('[data-sig]').forEach(function(b){ b.addEventListener('click', function(){
    st.sig = (st.sig===b.dataset.sig) ? '' : b.dataset.sig; st.limit=PAGE; pressed('[data-sig]','sig',st.sig); apply(); }); });
  document.querySelectorAll('[data-v]').forEach(function(b){ b.addEventListener('click', function(){
    st.v=b.dataset.v; st.limit=PAGE; pressed('[data-v]','v',st.v); apply(); }); });
  document.querySelectorAll('.co').forEach(function(b){ b.addEventListener('click', function(){
    st.co = st.co===b.dataset.co ? '' : b.dataset.co; st.limit=PAGE; pressed('.co','co',st.co);
    if(st.co) document.getElementById('postings').scrollIntoView({behavior:'smooth'}); apply(); }); });
  q.addEventListener('input', function(){ st.limit=PAGE; apply(); });
  sort.addEventListener('change', apply);
  more.addEventListener('click', function(){ st.limit+=PAGE; apply(); });
  document.addEventListener('keydown', function(e){ if(e.key==='/' && document.activeElement!==q){ e.preventDefault(); q.focus(); } });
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


def _display(board, names):
    return names.get(board) or board.replace("-", " ").title()


def _reason_parts(reason):
    """'open 517 days (published date) +25' -> ('Open 517 days (published date)', '+25')."""
    m = re.match(r"^(.*?)\s*(\+\d+)$", reason)
    text, pts = (m.group(1), m.group(2)) if m else (reason, "")
    return text[:1].upper() + text[1:], pts


def _link(url, text):
    if re.match(r"^https?://", url or ""):
        return '<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (_e(url), _e(text))
    return _e(text)


def _findings(scored_by_board, boards, names):
    """Plain sentences written from today's data: [(eyebrow, colour var, html body, small)]."""
    out = []
    allj = [(k, s) for k, sc in scored_by_board.items() for s in sc.values()]

    def keyed(key):
        return [(k, s) for k, s in allj if any(c["key"] == key for c in s.get("components", []))]

    talent = keyed("talent")
    if talent:
        (_, b), s = talent[0]
        one = len(talent) == 1
        out.append(("Talent pools", "--s-talent",
                    "<b>%d</b> posting%s say%s outright %s not a real vacancy, e.g. %s's &ldquo;%s&rdquo;."
                    % (len(talent), "" if one else "s", "s" if one else "", "it is" if one else "they are",
                       _e(_display(b, names)), _e(s["job"]["title"])),
                    "Candidates apply to these expecting a job."))

    bumped = sorted(keyed("bumped"), key=lambda x: -x[1]["days_open"])
    if bumped:
        (_, b), s = bumped[0]
        cos = sorted({_display(k[1], names) for k, _ in bumped})
        nf = sum(1 for _, x in bumped if x.get("label") != "ok")
        flagged_note = "" if nf == len(bumped) else " (%d of them flagged; the rest are too young for the company)" % nf
        out.append(("Kept alive", "--s-bumped",
                    "<b>%d</b> postings open 120+ days were edited this week%s. Longest: %s's &ldquo;%s&rdquo;, open "
                    "<b>%s</b> days." % (len(bumped), flagged_note, _e(_display(b, names)), _e(s["job"]["title"]),
                                         _fmt(s["days_open"])),
                    "At %s, boards that edit only a few postings a week." % _e(", ".join(cos))))

    ever = [(k, s) for k, s in allj if s.get("label") == "evergreen"]
    if ever:
        import collections
        by_day = collections.Counter((k[1], (s["job"].get("published_at") or "")[:10]) for k, s in ever)
        (cb, cday), cn = by_day.most_common(1)[0]
        cluster = ""
        if cn >= 3 and cday:
            titles = [s["job"]["title"] for k, s in ever if k[1] == cb and (s["job"].get("published_at") or "")[:10] == cday]
            cluster = " %s has %d of them, all published on %s: %s." % (
                _e(_display(cb, names)), cn, _e(cday), _e(", ".join(titles[:4])))
        out.append(("Evergreen", "--ever",
                    "<b>%d</b> postings have been open two years or more, %d of them three-plus.%s"
                    % (len(ever), sum(1 for _, s in ever if s["days_open"] >= 1095), cluster),
                    "Pipeline postings that collect applications whether or not a seat is open."))

    reposts = keyed("repost")
    if reposts:
        out.append(("Reposts", "--s-repost", "<b>%d</b> postings were taken down and reposted as new listings." % len(reposts),
                    "Same title, place and text under a new id."))

    if allj:
        (_, b), s = max(allj, key=lambda x: x[1].get("days_open", 0))
        out.append(("Oldest open posting", "--s-age",
                    "%s's &ldquo;%s&rdquo; has been open <b>%s</b> days, <b>%.0f&times;</b> the company's typical posting."
                    % (_e(_display(b, names)), _e(s["job"]["title"]), _fmt(s["days_open"]), s.get("age_ratio", 0)),
                    "Published %s." % _e((s["job"].get("published_at") or "")[:10])))

    known = [r for r in boards if r.get("pay_disclosed_pct") is not None]
    gaps = [r for r in known if r["pay_disclosed_pct"] < 100]
    if gaps:
        worst = min(gaps, key=lambda r: r["pay_disclosed_pct"])
        missing = [s for (_, b), s in allj
                   if b == worst["board"] and (s.get("pay") or {}) == {"required": True, "disclosed": False}]
        contract = sum(1 for s in missing if re.search(r"contract", s["job"]["title"], re.I))
        extra = (" %d of them are contractor roles." % contract) if contract and contract * 2 >= len(missing) else ""
        out.append(("Pay transparency", "--ghost",
                    "%s lists pay on <b>%.0f%%</b> of postings in pay-law locations. <b>%d of %d</b> companies list it on all."
                    % (_e(_display(worst["board"], names)), worst["pay_disclosed_pct"], len(known) - len(gaps), len(known)),
                    "%d of its postings have no range.%s" % (len(missing), extra)))
    elif known:
        out.append(("Pay transparency", "--okc", "All <b>%d</b> companies list pay wherever the law requires it." % len(known), ""))
    return out


def render_site(scored_by_board, snapshot_day, n_days, names=None):
    names = names or {}
    boards = board_rows(scored_by_board)
    flagged = flagged_rows(scored_by_board, date.fromisoformat(snapshot_day))
    order = {b["board"]: i for i, b in enumerate(sorted(boards, key=lambda r: r["board"]))}

    def color(b):
        return _AVATARS[order.get(b, 0) % len(_AVATARS)]

    median_of = {b["board"]: b.get("median_days_open") or 0 for b in boards}
    jobs = sum(b["jobs"] for b in boards)
    ghost = sum(b["likely_ghost"] for b in boards)
    ever = sum(b.get("evergreen", 0) for b in boards)
    stale = sum(b["stale"] for b in boards)

    find_html = "".join(
        '<div class="finding" style="--c:var(%s)"><div class="eyebrow">%s</div><p>%s</p>%s</div>'
        % (c, _e(t), body, ('<small>%s</small>' % small) if small else "")
        for t, c, body, small in _findings(scored_by_board, boards, names))

    flagged_pct = lambda b: b["ghost_pct"] + b.get("evergreen_pct", 0) + b["stale_pct"]
    top = max([flagged_pct(b) for b in boards] + [1.0])
    co_html = []
    for b in sorted(boards, key=lambda r: (-flagged_pct(r), r["board"])):
        nm = _display(b["board"], names)
        pay = "pay n/a" if b.get("pay_disclosed_pct") is None else "pay %.0f%%" % b["pay_disclosed_pct"]
        co_html.append(
            '<button class="co" type="button" data-co="%s" aria-pressed="false" aria-label="Filter postings to %s">'
            '<span class="av" style="background:%s">%s</span><span class="nm">%s</span><span class="pc">%.1f%%</span>'
            '<span class="stack"><i class="g" style="width:%.2f%%"></i><i class="e" style="width:%.2f%%"></i><i class="s" style="width:%.2f%%"></i></span>'
            '<span class="mt">%s open &middot; typical %sd &middot; %s</span></button>'
            % (_e(b["board"]), _e(nm), color(b["board"]), _e(_initials(nm)), _e(nm), flagged_pct(b),
               100 * b["ghost_pct"] / top, 100 * b.get("evergreen_pct", 0) / top, 100 * b["stale_pct"] / top, _fmt(b["jobs"]),
               _fmt(b.get("median_days_open") or 0), pay))

    card_html = []
    for r in flagged:
        nm = _display(r["board"], names)
        v = r.get("verdict") or ""
        vcls, vword = {"likely ghost": ("g", "ghost"), "evergreen": ("e", "evergreen")}.get(v, ("s", "stale"))
        comps = r.get("components") or []
        seg = "".join('<i style="--c:var(%s);width:%.2f%%" title="%s +%d"></i>'
                      % (SIGNAL_VAR.get(c["key"], "--dim"), min(c["points"], 100), _e(c["label"]), c["points"]) for c in comps)
        meter = ('<div class="meterwrap"><div class="meter" role="img" aria-label="Score %d of 100: %s">%s'
                 '<span class="t" style="left:%d%%" data-l="%d"></span><span class="t" style="left:%d%%" data-l="%d"></span></div></div>'
                 % (r["score"], _e(", ".join("%s +%d" % (c["label"], c["points"]) for c in comps)), seg,
                    STALE, STALE, LIKELY_GHOST, LIKELY_GHOST))
        why = "".join('<li style="--c:var(%s)"><i></i><span><b>%s.</b> %s</span><span class="p">+%d</span></li>'
                      % (SIGNAL_VAR.get(c["key"], "--dim"), _e(c["label"]), _e(c["detail"][:1].upper() + c["detail"][1:]),
                         c["points"]) for c in comps)
        med = median_of.get(r["board"], 0)
        days = r.get("days_open") or 0
        span = max(days, med, 1)
        life = ('<div class="life"><div class="bar"><i style="width:%.2f%%"></i><u style="left:calc(%.2f%% - 1px)" title="typical"></u></div>'
                '<div class="lbl"><span>open %sd</span><span>typical at %s: %sd</span></div></div>'
                % (100.0 * days / span, 100.0 * med / span, _fmt(days), _e(nm), _fmt(med)))
        tags = []
        if r.get("location"):
            tags.append('<span class="tag">%s</span>' % _e(r["location"][:42]))
        if r.get("department"):
            dept = " / ".join(dict.fromkeys(x.strip() for x in r["department"].split("/") if x.strip()))
            tags.append('<span class="tag">%s</span>' % _e(dept[:40]))
        if r.get("pay_summary"):
            tags.append('<span class="tag payok mono">%s</span>' % _e(re.sub(r"\s+", " ", r["pay_summary"]).strip()[:48]))
        elif r.get("pay_required") and r.get("pay_disclosed") is False:
            tags.append('<span class="tag paybad">No pay range (pay-law location)</span>')
        link = ('<a href="%s" target="_blank" rel="noopener noreferrer">View posting &rarr;</a>' % _e(r["url"])
                if re.match(r"^https?://", r.get("url") or "") else "<span></span>")
        sigs = " ".join(c["key"] for c in comps)
        text = " ".join([nm, r["board"], r["title"], r.get("location", ""), r.get("department", ""), r["reasons"]]).lower()
        card_html.append(
            '<article class="job" data-co="%s" data-verdict="%s" data-sigs="%s" data-score="%d" data-days="%d" data-ratio="%.1f" data-text="%s">'
            '<div class="jh"><span class="av" style="background:%s">%s</span><div><div class="who">%s</div>'
            '<h3>%s</h3></div><div class="sc %s"><b>%d</b><span>%s</span></div></div>'
            '%s%s<ul class="why">%s</ul><div class="tags">%s</div>'
            '<div class="jf">%s<span>%s</span></div></article>'
            % (_e(r["board"]), vword, _e(sigs), r["score"], days, r.get("age_ratio") or 0, _e(text),
               color(r["board"]), _e(_initials(nm)), _e(nm), _link(r.get("url"), r["title"]),
               vcls, r["score"], vword,
               meter, life, why, "".join(tags), link, _e(r["id"].split(":")[0])))

    sig_counts = {k: sum(1 for r in flagged if any(c["key"] == k for c in r.get("components") or [])) for k, *_ in SIGNALS}
    vcount = lambda w: sum(1 for r in flagged if r.get("verdict") == w)
    chips = ['<button class="chip" type="button" data-v="%s" aria-pressed="%s">%s <span class="mono">%s</span></button>'
             % (v, "true" if not v else "false", l, _fmt(len(flagged) if not v else vcount(full)))
             for v, l, full in (("", "All", ""), ("ghost", "Ghost", "likely ghost"),
                                ("evergreen", "Evergreen", "evergreen"), ("stale", "Stale", "stale, verify"))]
    chips.append('<span style="width:1px;height:22px;background:var(--line)"></span>')
    chips += ['<button class="chip" type="button" data-sig="%s" aria-pressed="false" style="--c:var(%s)"><i></i>%s <span class="mono">%d</span></button>'
              % (k, v, _e(lbl), sig_counts[k]) for k, lbl, v, _, _ in SIGNALS if sig_counts[k]]

    pay_rows, gaps = [], []
    for b in sorted(boards, key=lambda r: (r["pay_disclosed_pct"] if r.get("pay_disclosed_pct") is not None else 999, r["board"])):
        p = b.get("pay_disclosed_pct")
        pay_rows.append('<tr%s><td><span class="ring" style="--p:%s"></span>%s</td><td class="n">%s</td><td class="n">%s</td></tr>'
                        % (' class="low"' if p is not None and p < 95 else "", 0 if p is None else p,
                           _e(_display(b["board"], names)), _fmt(b.get("pay_law_postings") or 0),
                           "n/a" if p is None else "%.1f%%" % p))
    for (_, b), sc in sorted(scored_by_board.items()):
        for s in sc.values():
            if (s.get("pay") or {}) == {"required": True, "disclosed": False}:
                gaps.append('<li>%s<span>%s &middot; %s</span></li>'
                            % (_link(s["job"].get("url"), s["job"]["title"]), _e(_display(b, names)),
                               _e(s["job"].get("location") or "")))

    known = [b for b in boards if b.get("pay_disclosed_pct") is not None]
    req = sum(b.get("pay_law_postings") or 0 for b in known)
    listed = sum(round((b.get("pay_law_postings") or 0) * b["pay_disclosed_pct"] / 100) for b in known)
    how = "".join('<div style="--c:var(%s)"><b><i></i>%s<em>%s</em></b><p>%s</p></div>' % (v, _e(l), _e(p), _e(d))
                  for _, l, v, p, d in SIGNALS)
    ld = json.dumps({"@context": "https://schema.org", "@type": "Dataset", "name": "ghostwatch job-board scan",
                     "dateModified": snapshot_day, "url": SITE_URL})

    subs = {
        "CSS": _CSS, "JS": _JS.replace("{{PAGE}}", str(PAGE_SIZE)), "ICON": _ICON, "REPO": REPO_URL, "LD": ld,
        "DAY": _e(snapshot_day), "HISTORY": "first day of history" if n_days == 1 else "%d days of history" % n_days,
        "JOBS": _fmt(jobs), "GHOST": _fmt(ghost), "EVER": _fmt(ever), "STALE": _fmt(stale), "EVERY": "2", "NB": _fmt(len(boards)),
        "LG": str(LIKELY_GHOST), "ST": str(STALE), "LG1": str(LIKELY_GHOST - 1),
        "PAYPCT": ("%.0f%%" % (100.0 * listed / req)) if req else "n/a",
        "FINDINGS": find_html, "COS": "".join(co_html), "CHIPS": "".join(chips), "CARDS": "".join(card_html),
        "NFLAG": _fmt(len(flagged)), "PAYROWS": "".join(pay_rows), "HOW": how,
        "GAPS": ('<details class="gaps"><summary>%d postings in pay-law locations without a pay range</summary>'
                 '<ul class="gaplist">%s</ul></details>' % (len(gaps), "".join(gaps))) if gaps else "",
    }
    page = _PAGE
    for k, v in subs.items():
        page = page.replace("{{%s}}" % k, v)
    return page


_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>ghostwatch &middot; ghost jobs, measured daily</title>
<meta name="description" content="A daily scan of company job boards for ghost, evergreen and stale postings, and missing pay ranges. Every flag explains itself.">
<meta property="og:title" content="ghostwatch: ghost jobs, measured daily">
<meta property="og:description" content="{{GHOST}} likely ghosts and {{STALE}} stale postings among {{JOBS}} open jobs at {{NB}} companies.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpath d='M16 3C9.9 3 5 7.9 5 14v13.2c0 .9 1 1.4 1.7.8l2.6-2.2 2.6 2.2c.4.3.9.3 1.3 0L16 25.8l2.8 2.2c.4.3.9.3 1.3 0l2.6-2.2 2.6 2.2c.7.6 1.7.1 1.7-.8V14C27 7.9 22.1 3 16 3z' fill='%236ef2c4'/%3E%3C/svg%3E">
<script type="application/ld+json">{{LD}}</script>
<style>{{CSS}}</style></head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="#">{{ICON}}ghostwatch<small>v0.4</small></a>
  <nav class="nav"><a href="#findings">Findings</a><a href="#companies">Companies</a><a href="#postings">Postings</a><a href="#pay">Pay</a><a href="#method">Method</a><a href="{{REPO}}">GitHub</a></nav>
</div></header>

<main class="wrap">
  <section class="hero" style="margin-top:0">
    <div class="eyebrow live"><i></i>Live scan &middot; {{DAY}} &middot; {{HISTORY}}</div>
    <h1>Of <span class="n">{{JOBS}}</span> open jobs at {{NB}} companies, <span class="n g">{{GHOST}}</span> look like ghosts, <span class="n e">{{EVER}}</span> never close and <span class="n s">{{STALE}}</span> are going stale.</h1>
    <p>ghostwatch reads company job boards every morning and scores each posting on evidence it can show you: how old it is for that company, whether it was quietly bumped, reposted or written as a talent pool, and whether it lists pay where the law says it must.</p>
    <div class="readout">
      <div><span class="eyebrow">Scanned</span><b>{{JOBS}}</b><span class="sub">open postings, {{NB}} boards</span></div>
      <div class="g"><span class="eyebrow">Likely ghost</span><b>{{GHOST}}</b><span class="sub">score {{LG}}+</span></div>
      <div class="e"><span class="eyebrow">Evergreen</span><b>{{EVER}}</b><span class="sub">open {{EVERY}}+ years</span></div>
      <div class="s"><span class="eyebrow">Going stale</span><b>{{STALE}}</b><span class="sub">score {{ST}}+, old for company and team</span></div>
      <div class="a"><span class="eyebrow">Pay listed</span><b>{{PAYPCT}}</b><span class="sub">where the law requires it</span></div>
    </div>
  </section>

  <section id="findings">
    <div class="sh"><div><div class="eyebrow">Today</div><h2>Findings</h2></div><p>Written from this morning's data.</p></div>
    <div class="findings">{{FINDINGS}}</div>
  </section>

  <section id="companies">
    <div class="sh"><div><div class="eyebrow">By company</div><h2>Who has the most dead weight</h2></div>
      <p>Share of open postings flagged (red: likely ghost, violet: evergreen, amber: going stale). &ldquo;Typical&rdquo; is the company's median posting age. Click a company to filter.</p></div>
    <div class="cos">{{COS}}</div>
  </section>

  <section id="postings">
    <div class="sh"><div><div class="eyebrow">Evidence</div><h2>Flagged postings</h2></div>
      <p>Each bar is the score built from its signals, with ticks at {{ST}} (stale) and {{LG}} (ghost). The thin line compares how long it has been open with the company's typical posting.</p></div>
    <div class="toolbar">
      <label class="search"><input id="q" type="search" placeholder="Search title, company, team, place" aria-label="Search postings"><kbd>/</kbd></label>
      {{CHIPS}}
      <select id="sort" class="chip" aria-label="Sort"><option value="score">Highest score</option><option value="days">Open longest</option><option value="ratio">Most unusual for company</option></select>
      <span class="count" id="count">{{NFLAG}} postings</span>
    </div>
    <div class="jobs" id="jobs">{{CARDS}}</div>
    <p class="empty" id="empty" hidden>Nothing matches. Clear a filter or try another search.</p>
    <button class="chip more" id="more" type="button">Show more</button>
  </section>

  <section id="pay">
    <div class="sh"><div><div class="eyebrow">Data quality</div><h2>Pay transparency</h2></div>
      <p>Share of postings in US places with a pay-transparency law (CA, NY, CO, WA, IL, MD, MA, HI, MN, VT, NJ, DC) that list a pay range, from the posting text or the board's structured pay field.</p></div>
    <div class="card"><table class="pay"><thead><tr><th>Company</th><th style="text-align:right">Pay-law postings</th><th style="text-align:right">With pay</th></tr></thead><tbody>{{PAYROWS}}</tbody></table></div>
    {{GAPS}}
  </section>

  <section id="method">
    <div class="sh"><div><div class="eyebrow">Method</div><h2>How a posting is scored</h2></div>
      <p>Points add up. <b>Likely ghost</b>: {{LG}}+ points, which takes evidence beyond age. <b>Evergreen</b>: open {{EVERY}}+ years, a pipeline posting that never closes. <b>Going stale</b>: {{ST}}+ points, mostly from being several times older than that company's and team's typical posting. No ML model: the rules are in the code and every flag lists its evidence.</p></div>
    <div class="how">{{HOW}}</div>
    <p class="note">Limits: thresholds are judgment calls, not yet validated against hand labels. Repost detection needs several days of snapshots. Some roles are genuinely always open. Pay-law locations are matched by place name. Data comes from each company's public Greenhouse or Ashby board.</p>
  </section>

  <footer class="site"><span>Built by Nirmit Dagli &middot; <a href="{{REPO}}">source on GitHub</a></span><span class="mono">scan {{DAY}} &middot; not affiliated with any company listed</span></footer>
</main>
<script>{{JS}}</script>
</body></html>
"""
