# Groundedness Audit — Placement Intelligence Agent

Audit date: 2026-11-20
Scope: the five P0 sources selected by `artifacts/crawl_seed_registry.json`
Method: fetch the cited web pages, replay the exact crawl, compare every extracted
field against the page text, then fix and re-measure. No values below are inferred
without a page or test artifact to support them.

## Method and ground truth

1. Fetched every cited event page and every seed page, saving the HTML and text.
2. Replayed the crawler with the same seed registry, producing the same 58 pages
   the pipeline used.
3. Compared extracted company, date, branches, and role values against the page
   text.
4. Re-ran the full pipeline after each fix and compared counts.

Per-source ground truth observed on the live pages:

| Source | Ground truth observed | Before | After |
|---|---|---:|---:|
| AAA College of Engineering & Technology | 12 recruitment-drive detail pages, dated 24 Sep–11 Nov 2026 | 12 | 12 |
| RGUKT Basar | 21 accordion controls; 20 are recruitment/internship notices | 0 | 20 |
| GIET | 5 recruitment-drive detail pages reached by the crawl | 0 | 5 |
| GIET Archive (same institution) | 11 notice detail pages reached; 5 name a company | 0 | 5 |
| ADGIPS | Current placement-notice feed; Learning Routes drive (2026-11-04), no CTC | 0 | 1 |
| Trident Academy of Technology | WordPress login wall; no public notice content | 0 | 0 (honest; crawler now flags `AUTHENTICATION_REQUIRED`) |

## False positives found and fixed

1. **`Prime Vector Virtual` was not a company.** The page body says
   "Virtual Campus Recruitment Drive by Prime Vector, Hosur". The extractor took
   the marketing word "Virtual" from the title. Fixed by capturing the company
   after `by <company>` up to a comma/newline, and by dropping a trailing mode
   adjective only when the page also names the shorter company.
2. **Social navigation was extracted as a company.** GIET branch-drive notices
   begin with `Facebook X Twitter ... Youtube`; the title pattern joined the
   navigation label to the next heading. Fixed by requiring same-line separation
   and rejecting platform labels as company candidates.
3. **RGUKT header noise became company names.** Headers such as
   `T&P-096: ...`, `070: CAMPUS RECRUITMENT ...`, and
   `With reference to the Aakriti ...` produced `T&P`, `070`, and sentence
   fragments. Fixed with notice-header parsing and a tail trimmer.
4. **Duplicate leads for the same drive.** `Aakriti` (3 notices), `EdgeForce` (2),
   `Vespar` (2 across GIET and GIET Archive), and `Delphi` (2) produced 5 extra
   normalized events. Fixed with conservative identity keys: legal suffixes and
   punctuation are removed, `Archive` is folded into the institution, and an
   undated notice inherits a date only when the group has exactly one known date.
   Result after the fix: 42 candidates → 37 normalized events → 21 leads, with
   **zero duplicate company groups** in the lead artifact.

## False negatives found and fixed

1. **RGUKT produced zero events from a 20-notice feed.** The seed page is a
   Bootstrap accordion with each notice in a `card-body`. Added structural
   accordion extraction; each notice is now one candidate. 20 recovered.
2. **GIET detail pages were rejected as archives.** Each detail page repeats its
   own title in H1/H2 plus a `Location:` heading, which tripped the multi-notice
   guard. Fixed by deduplicating headings and requiring two *distinct*
   drive/recruitment headings. 5 recovered.
3. **`<Company> Campus Drive` titles produced no company.** GIET notice pages
   only carry the company in the title. Added a same-line title pattern with
   prefix/suffix cleanup. 5 recovered.
4. **Branch lists were dropped.** AAA pages use the narrative
   "for final-year students of the ... departments"; RGUKT uses
   `Eligible Branches:` blocks. Added narrative/labelled branch extraction and
   canonical codes. The normalizer also joined the list into one string, which
   dropped `MECH`; it now normalizes each code.
   Example: Innowell now carries 8 branches; Butterfly carries `MECH, ECE`;
   Testronix carries `MECH, CIVIL`.
5. **Dot-format dates were not parsed.** RGUKT writes `18.11.2026` and
   `20.11.2026`; the date regex accepted only `/` and `-`. Added `.` separators
   and protected `Last Date:` from being read as the event date.
   Bondada now resolves to `2026-11-18`; Butterfly's deadline to `2026-11-20`.
6. **Assessment notices were skipped.** `EPAM – Online Assessment` and
   `JSW RECRUITMENT` are real recruitment-process notices. Added narrow header
   patterns; both are now extracted.
7. **Official company pages were rejected as "wrong company".** Contact matching
   required the exact company string, so
   `Butterfly Edufields Pvt. Ltd.` did not match `butterflyedufields.com`.
   Fixed by scoring company identity with the same normalized matcher used for
   search results. After the fix the contact layer reports 0 wrong-company
   rejections; remaining rejections are 22 wrong-context and 2 sales, which is
   the intended conservatism for a recruitment-only contact policy.

## Final measured result

Latest live run: `run_923f623378af` — `PIPELINE_ACCEPTANCE = PASS`.

- 5/6 sources produced usable pages (Trident was denied by its login wall); 65 URLs fetched
- 64 usable pages examined
- 43 candidates
- 38 normalized events (5 duplicates collapsed)
- 20 qualified leads, 18 stale/rejected
- 102 field-level evidence records
- 20 leads persisted
- 5 leads are `HOT_OUTREACH_LEAD`: Bondada, VassarLabs, EPAM, EdgeForce, Innowell
- 0 duplicate company groups across the 20 leads
- Strict outreach: 1 qualified company (EdgeForce, ECE, 10.0 LPA); 37 review events

Test suite: `283 passed, 2 skipped, 13 deselected`.

## Remaining limitations (observed, not fixed)

- **Trident is an authentication wall.** The rendered page title is
  `Log In ‹ Department of Training & Placement`; the crawler now records
  `AUTHENTICATION_REQUIRED` and source health reports `DEGRADED`. Zero events is
  the honest result, not an extraction miss.
- **Crawl budget limits older GIET drives.** The GIET index lists older drives
  (TATA Power, Magna, Sany, HL Kelmove) that the bounded crawl does not visit.
  This is a discovery-budget choice, not an extraction defect.
- **Source coverage is the main limit.** ADGIPS is now included and verified, but
  its current Learning Routes drive states no CTC, so it lands in the outreach
  review list. Punjabi University's notice board needs a dedicated multi-notice
  parser; KIT Tiptur publishes a company list without CTC; several IIT/NIT pages
  are JS shells, recruiter instructions, statistics, or authenticated portals.
- **Anonymous branch drives are skipped.** Notices such as
  "Campus drive for B-Tech students of batch 2026-2027" name no company, so no
  lead candidate is emitted by design.
- **15 leads remain `UNKNOWN` temporally.** Their detail pages do not state a
  drive date; some dates exist only on the index page. No date is fabricated.
- **No verified recruitment phone in this run.** 18 raw phone candidates were
  found; all were official switchboards, sales lines, or pages without a
  recruitment-specific role. Verified-contact recall remains dependent on
  finding an explicit HR/campus-recruitment contact.

## Reproduce

```bash
python -m pytest -q
python scripts/run_pipeline.py run --require-yield
```

The acceptance report is written to `artifacts/pipeline_acceptance.md`
(machine-readable: `artifacts/pipeline_acceptance.json`). Runtime artifacts are
gitignored; re-running the command regenerates them from live pages.
