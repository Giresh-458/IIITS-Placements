# Outreach Company Workflow — Goal Alignment

Goal: monitor OTHER colleges for on-campus placement drives, identify the companies
that visited, and produce a contactable list for CSE/ECE placements at the configured
minimum packages.

## Qualification rules

A company enters `outreach_companies` only when all of these are true:

- It is not the home institution (`HOME_INSTITUTION`, default `IIIT Sri City`).
- The event has an explicit CSE branch (or `ALL_BRANCHES`) and `CTC >= CSE_MIN_LPA`
  (default 10.0), **or** an explicit ECE branch (or `ALL_BRANCHES`) and
  `CTC >= ECE_MIN_LPA` (default 6.5).
- The role is not a known non-technical role (`role_relevance != FALSE`).

Missing CTC or missing branches are **not assumed**. They go to
`outreach_review.json` with an explicit reason. Dates are not used as a hard
filter; freshness is reported instead, so older real drives remain visible.

## Sources

The pipeline currently selects 6 P0 sources:

| Source | Result |
|---|---|
| RGUKT Basar | 20 notices, including EdgeForce |
| AAA College of Engineering & Technology | 12 drives |
| GIET | 5 drives |
| GIET Archive | 5 named-company notices |
| Trident Academy of Technology | Login wall → `AUTHENTICATION_REQUIRED` |
| ADGIPS | Placement-notice category + current Learning Routes drive |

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
  `MISSING_CTC`, `MISSING_BRANCHES`, `BELOW_CSE_THRESHOLD`, `BELOW_ECE_THRESHOLD`,
  `BRANCH_NOT_TARGET`, `NON_TECH_ROLE`, `HOME_INSTITUTION`.

API and dashboard:

- `GET /outreach/companies`
- `GET /outreach/review`
- `GET /outreach/companies/export`
- Streamlit tab: **Outreach Companies** (with a review expander)

## Measured result — run `run_34ac9ebc167b`

- 6 sources selected, 5 usable (Trident login wall)
- 65 URLs fetched, 64 pages examined
- 43 candidates → 37 normalized (6 duplicates) → 15 leads
- 104 evidence records
- **0 qualified companies** with the minimum-CTC rule
- 37 review events:
  - 27 `MISSING_CTC`
  - 13 `MISSING_BRANCHES`
  - 4 `BELOW_CSE_THRESHOLD`
  - 6 `BELOW_ECE_THRESHOLD`
  - 3 `BRANCH_NOT_TARGET`

EdgeForce is the closest case: its RGUKT notice states `₹5.00 – ₹10.00 LPA`, so it
is recorded as `min=5.0 / max=10.0` and correctly remains in review because the
minimum is below the ECE 6.5 cutoff. Contact discovery produced 30 raw phone
candidates and 0 verified contacts; contact fields are empty/nil rather than
invented.

## What this means

The strict gate is working, but the current public source set does not currently
contain any drive whose **minimum** advertised CTC clears 10 LPA CSE / 6.5 LPA ECE.
The bottleneck is source coverage and explicit CTC data, not the qualification logic.
To grow the qualified list, add more public college notice feeds and parsers that
expose CTC and branches; do not relax the thresholds or assume missing values.

## Configuration

```env
HOME_INSTITUTION=IIIT Sri City
CSE_MIN_LPA=10.0
ECE_MIN_LPA=6.5
```

Run:

```bash
python scripts/run_pipeline.py run --require-yield
```
