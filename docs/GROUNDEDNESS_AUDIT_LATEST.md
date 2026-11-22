# Groundedness Audit — Latest Live Run

> Superseded qualification note: the CSE ≥ 10 / ECE ≥ 6.5 LPA gate was removed on
> 2026-11-22. The audit below records the earlier run and its zero-qualifier result;
> see `docs/OUTREACH_WORKFLOW.md` for the current branch-only result.

Date: 2026-11-21
Run: `run_7b93bee2a67d`
Scope: the six registered sources, 65 fetched URLs, 64 examined pages, 43 candidates, 37 normalized events, 0 outreach companies.

## Method

- Re-crawled the exact registry sources and saved every page.
- Compared all 37 outreach-review rows against the fetched page text: company presence, CTC, branches, and source URL.
- Scanned every no-candidate page for recruitment terms, LPA values, and branch terms.
- Inspected the RGUKT accordion card by card, including cards whose CTC/branches were null.
- Checked monthly-only compensation pages separately from annual LPA pages.

## False positives

**None found.** Every one of the 37 review companies appears on its cited page. Where the page states a value, the recorded value matches.

Spot checks that matched exactly:

| Company | Recorded | Page evidence |
|---|---|---|
| MSN Laboratories | 3.75 LPA, Chemical | `CTC: ₹3.75 LPA`, `Eligible Branch: Chemical Engineering` |
| Minto.ai | 3.6 LPA, CSE/ECE/EEE/MECH | card body |
| EdgeForce | 5.00–10.00 LPA, ECE | card body |
| Aakriti Constructions | 4.00–5.00 LPA, CSE | card body |
| Vistex | 4.5 LPA, CSE/IT/ECE/EEE | card body |
| Hexaware | 4.00–7.00 LPA | AAA page |
| Learning Routes | All Branches, MBA, no CTC | ADGIPS page states B.Tech All Branches, BBA/MBA; no LPA |
| ALTEK Metalcasters | CSE, no annual CTC | page gives ₹18,000/month; no annual LPA |
| Gerab India | no branches, no annual CTC | page gives ₹25,000/month; departments not specified |

No fabricated contacts: contact fields remain null; the user accepted null contacts.

Pages where CTC is null because the page itself has no CTC: all AAA rows except Hexaware, all GIET/GIET Archive rows, ADGIPS Learning Routes, Bondada, VassarLabs, Cadeploy, EPAM, Gerab, Testronix (monthly only), ALTEK (monthly only).

## False negatives

### 1. Branch label lost when prose mentions “branches” first — fixed

A RaceEL notice reads:

```
Interested and eligible students from the ECE and EEE branches are advised ...
• Eligible Branches: ECE and EEE
```

The old label regex matched the prose word “branches” before the actual label, captured the prose that followed, and returned no branches. Fixed by requiring a colon/hyphen after the label. A separate explicit `All Branches` pattern preserves the ADGIPS case, which has no colon.

- Regression tests: `test_prose_word_branches_does_not_hide_the_labeled_branch_list`, `test_all_branches_phrase_is_still_recognized_without_a_colon`.
- Current seed no longer carries the RaceEL card, so this fix does not change this run’s numbers; it prevents the same false negative on future notices.

### 2. RGUKT `/hub/notice/index` multi-notice page produces zero candidates

That page lists 20 notices, including three T&P notices: T&P-097 MSN Laboratories, T&P-096 Minto.ai, T&P-095 Butterfly Edufields. All three are already extracted from `/hub/tnp/index/0`; the rest are examination/general notices. So this is a redundant feed gap, not a unique missed company in this run. A dedicated notice-board parser would add duplicate records, not new drives.

### 3. Source coverage outside the six sources

The registry still does not crawl Punjabi University, KIT, or IIT/NIT placement pages. Those were checked earlier: KIT publishes a company list without CTC, the IIT/NIT pages are JS shells or require auth, and Punjabi’s board needs a multi-notice parser. This is a coverage limitation, not a silent extraction error in the current six sources. No source was added without verified parseable event + CTC content.

### 4. Monthly compensation is not annual CTC

ALTEK (₹18,000/month), Gerab (₹25,000/month), and Testronix (monthly stipend) correctly have `ctc = null`. Treating monthly pay as annual LPA would be a false positive.

## Is 0 qualified companies correct?

Yes, under the current minimum-of-range rule.

No page has a CSE minimum of 10 LPA or an ECE minimum of 6.5 LPA:

- EdgeForce: 5.00–10.00 LPA → minimum 5.0; does not qualify.
- Hexaware: 4.00–7.00 LPA → does not qualify.
- Aakriti: 4.00–5.00 LPA → does not qualify.
- Vistex: 4.5 LPA → does not qualify.
- All other stated packages are below both thresholds.
- All other events have no annual CTC.

If the business rule changes to “maximum of range counts,” EdgeForce becomes the only additional qualifier.

## Verification

- Pipeline: `PIPELINE_ACCEPTANCE = PASS`
- Stages: 6 sources, 65 URLs, 64 pages, 43 candidates, 37 events, 15 leads, 0 outreach.
- Tests: 288 passed, 2 skipped after the fixes.
- Evidence isolation: the dashboard export test now runs in a temporary cwd, so it no longer overwrites real `artifacts/run_history.jsonl`. `DatabaseManager.connect()` is idempotent, so a `TestClient` startup no longer replaces an in-memory test engine.
- No contact values were invented.
