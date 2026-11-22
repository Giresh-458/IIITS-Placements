# End-to-End Certification Record

Certification date: 2026-11-20
Repository: `Giresh-458/IIITS-Placements` at `main` (`e9f2afd` + local certification changes)
Platform: Windows, Python 3.11.0
Database: PostgreSQL 18.6 (isolated native cluster on `127.0.0.1:5433`)
Docker: not exercised (Docker Desktop daemon was unavailable; the native PostgreSQL service was used)

This record reflects an observed run on the date above. Live crawl yields vary by source; re-run the
commands below instead of treating these counts as permanent expectations.

Latest acceptance run: `run_62d0d50094b1` (2026-11-22), after removing the minimum-LPA gate.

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
| Crawling | PASS | 5/6 sources produced pages; 65 URLs fetched; Trident denied by its login wall |
| Extraction | PASS | 64 usable pages examined; 43 candidates found |
| Normalization | PASS | 37 normalized events from 43 candidates; 6 duplicates collapsed |
| Qualification | PASS | 21 qualified, 16 rejected |
| Evidence | PASS | 104 evidence records; 0 events without evidence |
| Contact Intelligence | PASS | Batch 7 output present (0 verified contacts) |
| Consolidation | PASS | 21 outreach leads; Batch 8 exceptions = 0 |
| Outreach | PASS | 21 companies with CSE/ECE branch eligibility; 16 review events |
| Persistence | PASS | Snapshot `snap_20261122191200_6a1df334` persisted 21 leads matching 21 consolidated leads |
| State | PASS | `terminal_status=SUCCESS`, 0 errors |
| Yield | PASS | 43 candidates, 21 leads, 21 persisted leads |

Run duration: 224.86 seconds. Persistence counters for this run: `inserts=0`, `updates=21`, `unchanged=0`
(the leads were already present from the preceding run and were updated under the new snapshot).

CSE and ECE are umbrella groups. CSE covers CSE, IT, AI&DS, AIML, cybersecurity,
and data science; ECE covers ECE, EEE, EIE, E&TC, instrumentation, and VLSI.
CTC is reported but is not a qualification cutoff. EdgeForce's page states
`₹5.00 – ₹10.00 LPA`, recorded as `min=5.0 / max=10.0`; it qualifies on its explicit ECE branch.

The crawl now records Trident's login form as `AUTHENTICATION_REQUIRED` instead of reporting it as a
healthy source; the pipeline accepts the run with the explicit warning that 1 of 6 sources produced no
usable page.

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
- `GET /leads/stats/summary` → `{"total_leads": 21, "by_priority": {"P3": 15, "P2": 6}, "by_contact_status": {"CONTACT_DISCOVERY_INCOMPLETE": 12, "NO_VERIFIED_PUBLIC_RECRUITMENT_PHONE": 9}, "by_operational_status": {"NEW": 21}}`
- `GET /outreach/companies` → 21 companies (CSE/ECE branch eligibility; no LPA cutoff)
- `GET /outreach/review` → 16 review events

## Certification scope and caveats

- The pipeline was executed against a real PostgreSQL database with real external network access.
- Docker Compose was not used; the native PostgreSQL instance was the database under test.
- Live crawl output is inherently volatile. A PASS with `--require-yield` proves that all stages
  executed and produced at least one candidate, lead, and persisted record in that run; it does not
  guarantee the same counts on a future run.
- Contact intelligence produced no verified contacts in this run, so the verified-contact branch
  (`VERIFIED_RECRUITMENT_CONTACT`) was not exercised end-to-end against live data. It remains covered
  by the offline test suite.
- The orchestrated and standalone execution paths both work but are still separate implementations;
  see `docs/repository_map.md`.
