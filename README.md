# ghostwatch

**Live report:** https://nirmitdagli.github.io/ghostwatch/ (rebuilt daily)

![ghostwatch report: summary, companies and flagged postings](docs/screenshot.png)

Monitors job-board data quality. Two jobs:

1. **Board monitor.** Daily snapshots of public company job boards (Greenhouse, Ashby, Lever).
   Scores each open posting for ghost / evergreen signals and reports a per-company ghost rate.
2. **Match audit.** Takes a list of job-search matches (for example from a job search engine)
   and checks each one against the company's own board: still open? posted date right?
   apply link legit?

Standard library only (Python 3.9+). No ML model; every flag carries a plain-English reason.

## Quick start

    python -m ghostwatch demo                 # synthetic data, no network
    python -m unittest discover -s tests      # 43 tests
    python -m ghostwatch collect              # snapshot every board in boards.txt
    python -m ghostwatch analyze --out REPORT.md
    python -m ghostwatch audit teardown/matches.csv --out teardown/AUDIT.md
    python -m ghostwatch eval --labels labels.csv
    python -m ghostwatch export --out-dir dashboard   # boards.json + flagged.json for a dashboard
    python -m ghostwatch site --out site/index.html   # static HTML report

The GitHub Action in `.github/workflows/collect.yml` runs `collect` + `analyze` daily, commits
the snapshot, and publishes the HTML report to GitHub Pages
(https://nirmitdagli.github.io/ghostwatch/), so the repost and age signals get stronger every day.

Snapshots keep one small record per job per day; each distinct description is stored once under
`data/texts/` by content hash, so the daily commit stays small even for large boards.

## Board signals (points)

| Signal | Points |
|---|---|
| Old for the company: `10·log2(days ÷ median) + 10·log2(days ÷ 180)`, where median is the company's or the team's (5+ postings), whichever is higher, bent onto a smooth curve `49·(1 − e^(−raw/35))`. Dates are the board's own published date | 0 to 49, never 50 |
| Newer copy open: the same title in the same place was opened 90+ days later and this one was left up | 10 |
| Bumped: edited this week although open 120+ days, on a board that edits under half its postings a week | 15 |
| Reposted: job disappears and a new id appears with the same title, a matching location and >=80% shared 3-word runs | 30 once, 50 twice+ |
| "Updated" date refreshed while the text is identical | 5 once, 15 twice+ |
| Talent-pool wording that describes the posting itself ("this is a talent pool", "not a specific vacancy") | 50 |
| Same posting copied to 5+ locations | 10 |

Verdicts, in this order:

- **Likely ghost**: 50+ points. Age alone tops out at 49, so this always needs evidence beyond age.
- **Evergreen**: open two years or more, a pipeline posting that never closes.
- **Going stale**: 30+ points, which takes several times the company's *and* the team's typical age.
- **OK**: everything else.

Age has no flat cap: 741 days and 1,704 days score differently. Measuring against the team as
well as the company means a slow-hiring team (research, leadership) isn't flagged for being slow.
On the 2026-12-07 scan of 2,415 postings that cut "going stale" from 190 to 89.

## Match audit checks

| Check | How |
|---|---|
| Liveness | Greenhouse / Lever single-job endpoints; Ashby board listing (fetched once per run). A job is "closed" only if its board is confirmed to exist; a missing board is "not checked" |
| Freshness | site's "posted" date vs the source's published date (Greenhouse `first_published` only, never `updated_at`; 3-day tolerance) |
| Apply link | apply URL host vs company name or initials (jobs.sie.com = Sony Interactive Entertainment). ATS hosts are allowed on a dot boundary only |

Recognized links: `boards.` / `job-boards.` / `job-boards.eu.greenhouse.io/<board>/jobs/<id>`,
Greenhouse embeds (`job_app?for=<board>&token=<id>`), `jobs.ashbyhq.com/<board>/<uuid>`,
`jobs.lever.co` / `jobs.eu.lever.co`, and company-hosted pages with `?gh_jid=` or `?ashby_jid=`.
For company-hosted links ghostwatch guesses the board token from the domain and company name and
only trusts a "live" hit. Put the real token in an optional `board` CSV column to also detect "closed".

Anything else is reported as "not checked" with the reason, never as a problem.

## Known limits

- Multi-location copies alone are not flagged (the demo's 6-city posting is a known miss).
- Age signals need history: a brand-new install only sees "first seen today" until snapshots build up,
  unless the source exposes a published date (Greenhouse `first_published`, Ashby `publishedAt`, Lever `createdAt`).
- Workday, iCIMS and other ATSs are not parsed yet.
- The EU Greenhouse API host (`boards-api.eu.greenhouse.io`) and Ashby's reply for an unknown board
  are handled from documentation and defensive code, not yet confirmed against live responses.
- The demo's precision/recall uses synthetic data with labels written for it. It checks the code
  runs; it is not an accuracy claim. Use `eval --labels` on postings you labeled yourself.

Built with AI assistance; design, labels and evaluation by Nirmit Dagli.
