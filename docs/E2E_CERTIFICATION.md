# End-to-End Certification Record

Certification date: 2026-11-20
Repository: `Giresh-458/IIITS-Placements` at `main` (`e9f2afd` + local certification changes)
Platform: Windows, Python 3.11.0
Database: PostgreSQL 18.6 (isolated native cluster on `127.0.0.1:5433`)
Docker: not exercised (Docker Desktop daemon was unavailable; the native PostgreSQL service was used)

This record reflects an observed run on the date above. Live crawl yields vary by source; re-run the
commands below instead of treating these counts as permanent expectations.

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

Result: `246 passed, 2 skipped, 13 deselected` (the 13 deselections are the live integration tests).

### Live integration suite

Command: `pytest tests/live_integration -m live_integration -q` with the API running and PostgreSQL reachable.

Result: `13 passed`.

### Orchestrated pipeline acceptance

Command: `python scripts/run_pipeline.py run --require-yield`
Run ID: `run_ad1ec34854c9`
Verdict: `PIPELINE_ACCEPTANCE = PASS`
Report: `artifacts/pipeline_acceptance.md` (machine-readable copy: `artifacts/pipeline_acceptance.json`)

| Stage | Result | Evidence from the run |
|---|---|---|
| Discovery | PASS | 5 crawlable sources selected from `artifacts/crawl_seed_registry.json` |
| Crawling | PASS | 5/5 sources produced pages; 58 URLs fetched |
| Extraction | PASS | 58 pages examined; 12 candidates found |
| Normalization | PASS | 12 normalized events from 12 candidates |
| Qualification | PASS | 1 qualified, 11 rejected |
| Evidence | PASS | 13 evidence records; 0 events without evidence |
| Contact Intelligence | PASS | Batch 7 output present (0 normalized contacts) |
| Consolidation | PASS | 1 outreach lead; Batch 8 exceptions = 0 |
| Persistence | PASS | Snapshot `snap_20261120164018_fa38a7ec` persisted 1 lead matching 1 consolidated lead |
| State | PASS | `terminal_status=SUCCESS`, 0 errors |
| Yield | PASS | 12 candidates, 1 lead, 1 persisted lead |

Run duration: 101.09 seconds. Persistence counters for this run: `inserts=0`, `updates=1`, `unchanged=0`
(the lead was already present from the preceding probe run and was updated under the new snapshot).

### Standalone persistence checks

- `python run_batch_9.py` → `BATCH 9 = PASS`; missing IDs = 0, unexpected IDs = 0.
- `python run_batch_10.py` → `BATCH 10 = PASS`; missing IDs = 0, unexpected IDs = 0.
- Both reported `Snapshot already ingested`, demonstrating idempotent re-ingestion of an unchanged snapshot.
- Both now report `DOCKER_VALIDATION = NOT_RUN` instead of a hardcoded Docker outcome.

### API smoke checks

- `GET /health` → `{"status": "ok"}`
- `GET /health/db` → `{"status": "ok"}`
- `GET /leads/stats/summary` → `{"total_leads": 1, "by_priority": {"P2": 1}, "by_contact_status": {"CONTACT_DISCOVERY_INCOMPLETE": 1}, "by_operational_status": {"NEW": 1}}`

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
