# Outreach Company Workflow — Goal Alignment

Goal: monitor OTHER colleges for on-campus placement drives, identify the companies
that visited, and produce a contactable list for CSE/ECE placements. CTC is reported
but is not used as a qualification cutoff.

## Qualification rules

A company enters `outreach_companies` only when all of these are true:

- It is not the home institution (`HOME_INSTITUTION`, default `IIIT Sri City`).
- The event has a CSE-family branch (CSE, IT, AI&DS, AIML, cybersecurity,
  data science) or an ECE-family branch (ECE, EEE, EIE, E&TC, instrumentation,
  VLSI), or `ALL_BRANCHES`.
- The role is not a known non-technical role (`role_relevance != FALSE`).

Missing branches are **not assumed**. They go to `outreach_review.json` with an
explicit reason. CTC is reported (minimum and maximum when the page gives a range)
but low or missing CTC does not block a company. Dates are not used as a hard
filter; freshness is reported instead, so older real drives remain visible.

## Sources

The pipeline selects 6 P0 college sources, plus two public off-campus RSS feeds
(loaded by the off-campus collector, not the college crawler):

| Source | Result |
|---|---|
| RGUKT Basar | 20 notices, including EdgeForce |
| AAA College of Engineering & Technology | 12 drives |
| GIET | 5 drives |
| GIET Archive | 5 named-company notices |
| Trident Academy of Technology | Login wall → `AUTHENTICATION_REQUIRED` |
| ADGIPS | Placement-notice category + current Learning Routes drive |
| **FreshersNow** (`freshersnow.com/category/off-campus/feed/`, pages 1–4) | Recent `Off Campus` items with dated detail pages |
| **OffCampusJobs4U** RSS | Latest 10 off-campus posts |
| **OffCampusJobs4U** 2026/2027 archives | Newest 15 links per archive page, with detail pages |

Sources are configured in `config/offcampus_sources.json`; adding or disabling a
source is a config edit, not a code change.

### How ADGIPS was added (verified)

On 2026-11-20 the ADGIPS placement-notice category listed a public drive:

- `Learning Routes | Campus Placement Drive | B.Tech (All Branches) /BBA/MBA | 2027 Batch`
- Page states `Eligible Courses: B.Tech (All Branches), BBA and MBA` and
  `Drive Date: 4th November 2026`.
- It does **not** state a CTC, so it appears in the review list, not the qualified list.

Two extractor defects blocked this source and were fixed:

1. The page uses a `sidebar-none` layout wrapper; the scoper deleted it because the
   class contains "sidebar", which removed the whole article.
2. The listing guard treated section headings such as "Placement Drive Details" as
   multiple notices. A listing now also requires multiple event links.

### Sources checked but not added

These were inspected; none currently provides a usable, structured on-campus event
with the required CTC/branch data:

- **KIT Tiptur** (`kittiptur.ac.in/placements`): company-history table without CTC
  or per-drive dates.
- **Punjabi University e-Notice Board**: a single very large multi-notice page with
  current notices, but no per-notice detail pages and no consistent CTC; it needs a
  dedicated notice-board parser.
- **IIT Bombay / IIT Delhi / IIT Kanpur / IIT BHU / NITK**: JS shells, recruiter
  instructions, statistics, or authenticated portals; not public event feeds.
- **ADGIPS Infosys pages**: real, but stale (2026 batch) and not in the current
  category feed.

## Outputs

Each Batch 8 run writes:

- `artifacts/outreach_companies.json` — qualified companies, grouped across colleges,
  with drives, fit flags, best CTC, freshness, contacts and candidate contact routes.
- `artifacts/outreach_companies.csv` — flat export for outreach work.
- `artifacts/outreach_review.json` — every non-qualified event with reasons such as
  `MISSING_BRANCHES`, `BRANCH_NOT_TARGET`, `NON_TECH_ROLE`, `HOME_INSTITUTION`.

API and dashboard:

- `GET /outreach/companies`
- `GET /outreach/review`
- `GET /outreach/companies/export`
- Streamlit tab: **Outreach Companies** (with a review expander)

## Measured result — run `run_23af49dbd4e6`

- 6 college sources selected, 4 usable (RGUKT `/hub/tnp/index/0` now returns 404; Trident login wall)
- 51 URLs fetched, 49 pages examined
- 7 off-campus source requests: 91 recent items, 80 detail pages, 51 candidates
  after closed/non-technical filters
- 74 candidates → 72 normalized → 56 leads → **35 outreach companies**
- **22 off-campus companies**, including Johnson Controls, Delta Air Lines,
  Akamai, Apple, GE Vernova, Barclays, NTT DATA, AON, Honeywell, Citigroup,
  IQVIA, Microsoft, Equifax, Baxter, Birlasoft, Capco, Duck Creek, Flex, Ford,
  Maersk, Deloitte, and Kyndryl
- 30 review events:
  - 26 `MISSING_BRANCHES`
  - 4 `BRANCH_NOT_TARGET`

Off-campus entries use the RSS publication date or detail-page publication date
and any explicit deadline found on the page. Closed drives and drives past their
deadline are skipped; no date, CTC, or branch is invented. FreshersNow pages 1–4
and the newest OffCampusJobs4U archive entries are used so recent drives do not
disappear when page 1 rotates.

## What this means

The branch gate is doing the filtering; package no longer blocks a company.
Off-campus feeds add current drives, but some FreshersNow detail pages
omit the qualification table, so those entries stay in review rather than being
guessed. Add more public feeds or parsers that expose branches to grow the list;
do not assume missing values.

## Configuration

```env
HOME_INSTITUTION=IIIT Sri City
OFFCAMPUS_RECENT_DAYS=14
```

Run:

```bash
python scripts/run_pipeline.py run --require-yield
```
