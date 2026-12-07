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
    python -m unittest discover -s tests      # 42 tests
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
| Open 60 / 90 / 180 / 365+ days (source published date, else first seen) | 5 / 10 / 15 / 25 |
| Reposted: job disappears and a new id appears with the same title, a matching location ("Remote - US" = "Remote (United States)") and >=80% shared 3-word runs | 30 once, 50 twice+ |
| "Updated" date refreshed while the text is identical | 5 once, 15 twice+ |
| Talent-pool wording that describes the posting itself ("this is a talent pool", "not a specific vacancy", "join our talent community") or in the title | 50 |
| Same posting copied to 5+ locations | 10 |

Score 50+ = "likely ghost or evergreen", 25-49 = "stale, verify".
On live boards a third of postings are 90+ days old, so age is weak evidence: alone it only
reaches "verify" at a year. Talent-pool self-descriptions or repeated reposting are enough on
their own. The talent-pool pattern ignores job duties ("source niche talent pools") and marketing
copy ("evergreen programs"); on 2,420 live postings it matched 2, both real.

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

- Always-hiring roles open a year+ still get "verify". Multi-location copies alone are no longer flagged
  (the demo's 6-city posting is a known miss).
- Age signals need history: a brand-new install only sees "first seen today" until snapshots build up,
  unless the source exposes a published date (Greenhouse `first_published`, Ashby `publishedAt`, Lever `createdAt`).
- Workday, iCIMS and other ATSs are not parsed yet.
- The EU Greenhouse API host (`boards-api.eu.greenhouse.io`) and Ashby's reply for an unknown board
  are handled from documentation and defensive code, not yet confirmed against live responses.
- The demo's precision/recall uses synthetic data with labels written for it. It checks the code
  runs; it is not an accuracy claim. Use `eval --labels` on postings you labeled yourself.

Built with AI assistance; design, labels and evaluation by Nirmit Dagli.
