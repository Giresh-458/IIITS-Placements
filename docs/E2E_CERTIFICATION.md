# End-to-End Certification Record

Certification date: 2026-11-20
Repository: `Giresh-458/IIITS-Placements` at `main` (`e9f2afd` + local certification changes)
Platform: Windows, Python 3.11.0
Database: PostgreSQL 18.6 (isolated native cluster on `127.0.0.1:5433`)
Docker: not exercised (Docker Desktop daemon was unavailable; the native PostgreSQL service was used)

This record reflects an observed run on the date above. Live crawl yields vary by source; re-run the
commands below instead of treating these counts as permanent expectations.

Latest acceptance run: `run_23af49dbd4e6` (2026-12-01), with config-driven paginated off-campus sources.
Verification database: local SQLite at `scratchpad/offcampus_pipeline.db` because the isolated PostgreSQL 18 cluster was crashing on a Windows backend exception; production remains PostgreSQL.

## Reproduction

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# .env must point DATABASE_URL at an available PostgreSQL database
.venv\Scripts\alembic.exe upgrade head

.venv\Scripts\python.exe scripts\run_pipeline.py validate-config
.venv\Scripts\python.exe scripts\run_pipeline.py health
.venv\Scripts\python.exe scripts\run_pipeline.py run --require-yield
```

Start the API for the live test suite:

```bash
.venv\Scripts\python.exe -m uvicorn src.app.main:app --host 127.0.0.1 --port 8000
```

```bash
set LIVE_DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5433/placement_db
set API_BASE_URL=http://127.0.0.1:8000
.venv\Scripts\python.exe -m pytest tests/live_integration -m live_integration -q
```

## Results

### Offline test suite

Command: `python -m pytest -q`

Result: `285 passed, 2 skipped, 13 deselected` (the 13 deselections are the live integration tests).

### Live integration suite

Command: `pytest tests/live_integration -m live_integration -q` with the API running and PostgreSQL reachable.

Result: `13 passed`.

### Orchestrated pipeline acceptance

Command: `python scripts/run_pipeline.py run --require-yield`
Run ID: `run_34ac9ebc167b`
Verdict: `PIPELINE_ACCEPTANCE = PASS`
Report: `artifacts/pipeline_acceptance.md` (machine-readable copy: `artifacts/pipeline_acceptance.json`)

| Stage | Result | Evidence from the run |
|---|---|---|
| Discovery | PASS | 6 crawlable sources selected from `artifacts/crawl_seed_registry.json` |
| Crawling | PASS | 4/6 sources produced pages; 51 URLs fetched; Trident login wall and RGUKT 404 |
| Extraction | PASS | 49 usable pages + 91 off-campus source items; 74 candidates (51 off-campus) |
| Normalization | PASS | 72 normalized events from 74 candidates; 2 duplicates collapsed |
| Qualification | PASS | 56 qualified, 16 rejected |
| Evidence | PASS | 303 evidence records; 0 events without evidence |
| Contact Intelligence | PASS | Batch 7 output present (0 verified contacts) |
| Consolidation | PASS | 56 outreach leads; Batch 8 exceptions = 0 |
| Outreach | PASS | 35 companies with CSE/ECE branch eligibility; 22 off-campus; 30 review events |
| Persistence | PASS | Snapshot `snap_20261201143139_cb73f5a3` persisted 56 leads matching 56 consolidated leads |
| State | PASS | `terminal_status=SUCCESS`, 0 errors |
| Yield | PASS | 74 candidates, 56 leads, 56 persisted leads |

Run duration: 565.61 seconds. Persistence counters for this run: `inserts=7`, `updates=49`, `unchanged=0`.

CSE and ECE are umbrella groups. CSE covers CSE, IT, AI&DS, AIML, cybersecurity,
and data science; ECE covers ECE, EEE, EIE, E&TC, instrumentation, and VLSI.
CTC is reported but is not a qualification cutoff. Off-campus drives come from
the config-driven FreshersNow pages and OffCampusJobs4U RSS/archives; closed drives
and past deadlines are skipped. RGUKT's old T&P seed returns 404, so its package-rich
campus entries are temporarily unavailable rather than reused from stale data.

The crawl records Trident's login form as `AUTHENTICATION_REQUIRED` and RGUKT's old
T&P URL as HTTP 404; the pipeline accepts the run with the explicit warning that 2
of 6 sources produced no usable page.

The page-level comparison, false positives, false negatives, and remaining limitations are recorded
in [`docs/GROUNDEDNESS_AUDIT.md`](GROUNDEDNESS_AUDIT.md).

### Standalone persistence checks

- `python run_batch_9.py` → `BATCH 9 = PASS`; missing IDs = 0, unexpected IDs = 0.
- `python run_batch_10.py` → `BATCH 10 = PASS`; missing IDs = 0, unexpected IDs = 0.
- Both reported `Snapshot already ingested`, demonstrating idempotent re-ingestion of an unchanged snapshot.
- Both now report `DOCKER_VALIDATION = NOT_RUN` instead of a hardcoded Docker outcome.

### API smoke checks

- `GET /health` → `{"status": "ok"}`
- `GET /health/db` → `{"status": "ok"}`
- `GET /leads/stats/summary` → `{"total_leads": 56, "by_priority": {"P0": 25, "P1": 1, "P2": 23, "P3": 7}, "by_contact_status": {"CONTACT_DISCOVERY_INCOMPLETE": 41, "NO_VERIFIED_PUBLIC_RECRUITMENT_PHONE": 15}}`
- `GET /outreach/companies` → 35 companies (CSE/ECE branch eligibility, including 22 off-campus)
- `GET /outreach/review` → 30 review events

## Certification scope and caveats

- The certification run used a local SQLite verification database with real external network access because the isolated PostgreSQL cluster was crashing; the application and production configuration remain PostgreSQL.
- Docker Compose was not used; the SQLite verification database was used for this run.
- Live crawl output is inherently volatile. A PASS with `--require-yield` proves that all stages
  executed and produced at least one candidate, lead, and persisted record in that run; it does not
  guarantee the same counts on a future run.
- Contact intelligence produced no verified contacts in this run, so the verified-contact branch
  (`VERIFIED_RECRUITMENT_CONTACT`) was not exercised end-to-end against live data. It remains covered
  by the offline test suite.
- The orchestrated and standalone execution paths both work but are still separate implementations;
  see `docs/repository_map.md`.
