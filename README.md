# ghostwatch

**Reads 12 companies' public job boards every day and flags dead postings, with the evidence for each.**
<!-- stats:tldr -->On the 2026-12-26 scan: 2,387 open postings, 22 open two years or more, Glean's oldest open for 1,723 days.<!-- /stats:tldr -->
Built by Nirmit Dagli with an AI coding assistant, and recalibrated each round against live data.

**Live report:** https://nirmitdagli.github.io/ghostwatch/ (rebuilt every morning, so its numbers move day to day)

![ghostwatch report: findings, companies and flagged postings](docs/screenshot.png)

## The problem

A "ghost job" is a posting with no real seat behind it: a talent pool dressed as a vacancy, a role
that was filled months ago and never taken down, or one that gets reposted to look fresh. Job seekers
spend hours applying to them. Job search engines that aggregate postings inherit the problem: if the
source is dead, the match is dead.

Nobody can see inside a company's hiring pipeline, so ghostwatch doesn't claim to know which jobs are
fake. It does something narrower and checkable: it reads the companies' **own public job boards**
every day and flags postings whose public behaviour looks like a ghost. Every flag shows its
evidence in plain English, so you can disagree with it.

It has two jobs:

1. **Board monitor.** Daily snapshots of public company job boards (Greenhouse, Ashby, Lever). It
   scores every open posting, gives it a verdict, and reports per company: how much dead weight it
   carries, how long its postings usually stay up, and whether it lists pay where the law requires it.
2. **Match audit.** Takes a list of job-search matches (for example from a job search engine) and
   checks each one against the company's own board: is it still open, is the posted date right, is
   the apply link legitimate? *Status: built and unit-tested, not yet run on a real set of matches.*

Standard library only (Python 3.9+). No ML model: the rules are in `ghostwatch/signals.py`.

## What it found (latest scan: <!-- stats:scan -->2026-12-26<!-- /stats:scan -->)

<!-- stats:findings -->
12 companies, 2,387 open postings. Every count here and on the live page is a count of postings: a role listed in two cities is two postings.

| Verdict | Count | What it means |
|---|---|---|
| Likely ghost | 19 | Evidence beyond age: talent-pool wording, reposts or quiet edits (Glean, MongoDB, OpenAI, Sony Interactive Entertainment; 3 of them describe themselves as a talent pool) |
| Evergreen | 22 | Open 730+ days; 8 of them three years or more. Oldest: Glean, 1,723 days, 17x the company's typical posting (3 roles published the same day, 2022-04-08) |
| Going stale | 180 | Several times older than both the company's and the team's typical posting |
| OK | 2,166 |  |

Pay transparency, for postings in places with a pay-range law (CA, NY, CO, WA, IL and others): 7 of 12 companies list a range on every one. Lowest: ClickHouse at 79% (4 of 19 such postings without one).
<!-- /stats:findings -->

The numbers in this section are rewritten by the daily workflow from the same run as the live page,
so the two always match. History started on 2026-12-07; repost detection needs several days of
snapshots, so early numbers are mostly age- and text-based.

## Quick start

    python -m ghostwatch demo                 # synthetic data, no network
    python -m unittest discover -s tests      # 45 tests
    python -m ghostwatch collect              # snapshot every board in boards.txt
    python -m ghostwatch analyze --out REPORT.md
    python -m ghostwatch audit teardown/matches.csv --out teardown/AUDIT.md
    python -m ghostwatch eval --labels labels.csv
    python -m ghostwatch export --out-dir dashboard   # boards.json + flagged.json for a dashboard
    python -m ghostwatch site --out site/index.html   # static HTML report
    python -m ghostwatch readme                       # refresh the numbers in this README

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
On the 2026-12-07 data that cut "going stale" from 190 to 89.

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

## How it got here

I built ghostwatch with an AI coding assistant (Claude) in short loops: change the engine, run it on
live data, read the output, find what is wrong, fix it. I set the direction and reviewed each round;
the assistant wrote most of the code. Each round, real boards showed a problem that the synthetic demo data hid.

**v0.2: the starting point.** It had a working collector and scorer, but a review found real gaps.
The audit couldn't read EU Greenhouse links, Greenhouse embeds or company-hosted `?gh_jid=` links.
A board that had moved to another ATS made every one of its jobs look "closed". Freshness was
compared against `updated_at`, which companies touch all the time. Every day's snapshot also stored
every job description again.

**v0.3: correctness.** Fixed link coverage. A job is now "closed" only when its board is confirmed
to exist; otherwise it is "not checked" with a reason. Freshness uses `first_published` only.
Descriptions are stored once by content hash. Hosted on GitHub with a daily Action.

**First live run: the recalibration.** 2,420 postings from 12 boards showed two problems:
- The talent-pool regex matched ordinary job text ("evergreen programs", recruiters "sourcing niche
  talent pools"). About 10 of 23 "likely ghost" flags were false. It now only matches a posting that
  describes *itself* as a pool: 2 hits, both real. The false phrases became regression tests.
- A third of all postings are 90+ days old, so 719 of 721 "stale" flags were age alone. Age was cut
  back hard.

**A UI people can open.** A static GitHub Pages site, rebuilt by the same Action every morning, so the
results are a link rather than a repo to clone. First version: job cards.

**Engine v2: the score was a step function.** 142 of 146 flags scored exactly 25 (365+ days old).
A list where everything scores the same says nothing. So:
- Age became continuous and **relative to the company**: being 300 days old means something
  different at a company whose postings usually last 35 days than at one where they last 100.
  Reasons now read "9.4x ClickHouse's median; the oldest of its 212 postings".
- **Bumped this week**: an old posting edited in the last 7 days. This only counts on boards that
  edit selectively; MongoDB, Sony and Schrödinger touch every posting weekly, so there it means nothing.
- **Pay transparency** as its own check. This caught a bug in my own collector: Ashby keeps pay in a
  field the collector wasn't requesting (`includeCompensation=false`), which made every Ashby company look like
  it hid pay. I also added Greenhouse `pay_input_ranges`, and taught the text matcher the formats
  live postings actually use ("$41/hr to $63/hr", "$200-230K", "USD 120k-150k").

**"Why is everything stale?"** Verified against the data: 210 of 214 stale flags were age only,
because age was capped just under the ghost line. A posting open 4.6 years landed in the same bucket
as one open 5 months. The dates were real: they come from the boards' own `first_published` /
`publishedAt`, and every posting was still listed that day. Fix: a separate **Evergreen** verdict for
anything open two years or more.

**"Every evergreen scores 45."** The age cap again. Age now follows a smooth curve,
`49·(1 − e^(−raw/35))`, that keeps rising but never reaches 50, so 1,704 days scores higher than 741.
And since "going stale" was still mostly age, two pieces of evidence were added:
- **Team-relative age**: compare with the company's median *or* the team's, whichever is higher, so
  a slow-hiring team isn't flagged for being slow.
- **Newer copy open**: the company opened the same role in the same place 90+ days later and left
  the old one up (MongoDB has "Enterprise Account Executive, Growth" open three times, the oldest at
  623 days).

Going stale fell from 190 to 89. Likely ghost fell from 4 to 2: two old postings edited this week
no longer cross 50 on age plus the edit alone. I think that's right, since a quiet edit is
suspicious but not proof.

**The design.** The report moved from generic cards to an instrument-style page. A sentence at the top
carries the day's numbers, findings are written from that morning's data, and each posting shows a
segmented score meter with the stale and ghost lines marked. A second bar compares its age with the
company's typical posting. Every number links back to its evidence.

### What I learned

- Synthetic data tells you the code runs. Only live data tells you whether the rules are right; every
  major fix came from reading real output.
- If most flags share one score, the score is broken, even when each flag is technically true.
- Age is the weakest signal and the easiest one to over-trust. It needs context (company, team) and
  a ceiling, and it should never decide "ghost" alone.
- Check your own collector before blaming the companies: the "Ashby hides pay" finding was my bug.

## Known limits

- Thresholds (30 stale, 50 ghost, 2 years evergreen) are judgement calls, not fitted to labelled
  data. `eval --labels` exists so they can be checked against postings someone labelled by hand.
- Multi-location copies alone are not flagged (the demo's 6-city posting is a known miss).
- Age signals need history: a brand-new install only sees "first seen today" until snapshots build up,
  unless the source exposes a published date (Greenhouse `first_published`, Ashby `publishedAt`, Lever `createdAt`).
- Workday, iCIMS and other ATSs are not parsed yet.
- The EU Greenhouse API host (`boards-api.eu.greenhouse.io`) and Ashby's reply for an unknown board
  are handled from documentation and defensive code, not yet confirmed against live responses.
- The demo's precision/recall uses synthetic data with labels written for it. It checks the code
  runs; it is not an accuracy claim. Use `eval --labels` on postings you labeled yourself.

## Next

- Run the match audit on a real set of job-search matches and publish the result.
- Let the history build: reposts and fake "updated" dates need a week or more of snapshots.
- Hand-label a sample of flagged and unflagged postings and publish precision and recall from real data.
- Add Workday and iCIMS, where many large companies post.
- Add more boards.

Design and review by Nirmit Dagli; code written with an AI coding assistant (Claude).
