# Deep Check — Problems Found and Fixed

Date: 2026-11-20
Scope: current `main` working tree after the groundedness audit
Method: static scans, targeted behavior probes, full pytest suite, live crawl, live API tests,
and `docker compose config`. Every item below was reproduced before the fix or verified after it.

## Verification summary

- Test suite: `269 passed, 2 skipped, 13 deselected`
- Live pipeline: `run_d7a0f4b2769a` → `PIPELINE_ACCEPTANCE = PASS`
  - 4/5 sources produced usable pages; 58 URLs fetched; 57 usable pages
  - 42 candidates → 37 normalized events (5 duplicates) → 21 leads → 21 persisted
  - 97 evidence records; 0 errors; Trident reported as `AUTHENTICATION_REQUIRED`
- Live API suite: `13 passed`
- Live API checks: 21 leads; branch filter `AI_DS` returns 1; source health reports
  RGUKT 20 events, GIET 5, GIET Archive 5, AAA 12, Trident `DEGRADED`, other
  registry sources `NOT_CRAWLED`
- Batch 9 and Batch 10: `PASS`; DB log now prints `***:***@127.0.0.1`
- `docker compose config`: valid

## Problems fixed

1. **Branch normalization produced false branches from substrings.**
   `Physics → CSE`, `Digital Marketing → IT`, `Economics → CSE`, and the canonical
   code `AI_DS` was dropped. Replaced substring checks with word-boundary/alias
   patterns and direct canonical-code handling. Regression tests cover both the
   false positives and `AI_DS`.
2. **Hardcoded dates in production code.**
   `extract_dates` defaulted to `2026-10-04`, and candidate recency used a fixed
   `2026-09-20 … 2026-10-04` window. Both now use the current date.
3. **Extraction telemetry was wrong for inline feeds.**
   Accordion candidates use `#anchor` URLs, so the seed page counted as having no
   candidates (reported 36 empty pages instead of 35). Base URLs are now counted.
4. **Acceptance could pass after total normalization loss.**
   `normalized <= candidates` is true for `0/42`. Added the requirement that a
   non-empty candidate set must normalize to at least one event. Test added.
5. **API ignored the `branch` filter.**
   The parameter was accepted and never applied. Implemented against the stored
   JSON branch list and covered by an API test.
6. **Operational status updates could not persist on PostgreSQL.**
   `AuditLog.previous_state/new_state` are string columns but received dicts.
   Values are now JSON-encoded. Test asserts the persisted audit row.
7. **Dashboard rendered no leads.**
   It requested `page_size=500` while the API caps at 100, producing a 422 and an
   empty list. The dashboard now paginates at 100 and uses `API_BASE_URL`.
8. **Source health was misleading.**
   `events_found` came from Stage 2 crawl telemetry, which is always 0, and every
   registry source not in the last crawl was counted as failed. Events now come
   from `extraction_telemetry.candidates_by_source`; uncrawled sources report
   `NOT_CRAWLED`; the dashboard only flags real failures. Run records now persist
   `extraction_telemetry`. Tests cover `HEALTHY`, `DEGRADED`, and `NOT_CRAWLED`.
9. **`ENABLE_SCHEDULED_CRAWLS` in `.env` did nothing.**
   The API read `os.environ`, but pydantic loads `.env` into `settings`. It now
   reads `settings.enable_scheduled_crawls` and
   `settings.scheduler_interval_seconds`. Settings parsing test added.
10. **Trident's login wall was reported healthy.**
    HTTP 200 login pages were counted as successful. The crawler now detects a
    short page containing a password field and marks the source
    `AUTHENTICATION_REQUIRED`. Live run reports 4/5 sources and `DEGRADED` health.
11. **Database credentials were logged.**
    `DatabaseManager.connect` printed the full URL including user/password. It now
    redacts userinfo (`***:***@host`).
12. **Docker deployment was broken in several ways.**
    - Nested Compose interpolation for `DATABASE_URL` was not valid.
    - `.env.example`'s `localhost` URL would be used inside the API container.
    - Migrations were never applied.
    - The image did not install Playwright browsers.
    - No `.dockerignore`, so `.venv`, `.git`, and runtime artifacts entered builds.
    - No Postgres volume, so data was lost on `down`.
    Fixed all six; Compose now computes the `db` URL, waits for a healthy DB, runs
    `alembic upgrade head` before Uvicorn, persists `pgdata`, installs Chromium,
    and keeps only the two registry inputs from `artifacts/`.
13. **One malformed run-history line discarded the entire history.**
    Metrics and CSV export now skip invalid JSON lines individually.
14. **Dashboard "Unverified / No Phone" counted the wrong data.**
    It inspected the contacts endpoint (verified contacts only). It now counts
    leads with no-phone/incomplete contact status.
15. **Batch 7 report had broken sections and a misleading claim.**
    It claimed pytest output was below (it was not), omitted the no-phone table,
    and had duplicate/missing section letters. Sections are now I–L with the
    no-phone table, and the test statement is truthful.
16. **Batch 9/10 leaked a connection on the DB-unavailable path.**
    Both now disconnect before returning.
17. **The test suite destroyed live artifacts and created a stray `file`.**
    Pipeline tests wrote into the real `artifacts/`; SQLite URLs were missing
    `uri=true`, so SQLite created a literal file named `file` on Windows.
    Added a session fixture that snapshots/restores `artifacts/`, and fixed all
    SQLite URIs. Verified: artifacts preserved and no stray file after a full run.
18. **Pipeline subprocess calls assumed the repo root was the cwd.**
    Batch 7/8 are now invoked by absolute path while keeping the caller's cwd for
    artifacts. Tests updated to accept the absolute path.
19. **Remaining silent exception paths narrowed/logged.**
    Date parsing, eligibility parsing, JSON-LD parsing, snapshot-diff writing, and
    run-history reading now catch specific errors; the diff write logs a warning.
20. **Alert filtering happened after pagination construction.**
    Filters are now applied before ordering/limit/offset.

## Remaining limitations (not code defects)

- Trident remains an authentication wall. It is now reported honestly as
  `AUTHENTICATION_REQUIRED` / `DEGRADED`, not as a healthy source.
- Older GIET drives are outside the bounded crawl budget.
- Anonymous branch-drive notices name no company and are skipped by design.
- 15 leads remain temporally `UNKNOWN` because their pages state no drive date.
- No verified recruitment phone was found; all 25 raw candidates were
  switchboards, sales lines, or lacked a recruitment-specific role.
- Docker image build was not executed because the Docker daemon is unavailable in
  this environment; `docker compose config` validation passed.
