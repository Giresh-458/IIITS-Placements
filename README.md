# Placement Intelligence Agent

A self-hosted, evidence-backed platform for college placement intelligence, hiring event extraction, and recruiter outreach discovery. Configured with a default target profile for IIIT Sri City (CSE/ECE programs).

## 1. Problem Addressed

College placement notifications and campus recruitment updates across Indian technical institutions are fragmented across unstructured formats—dynamic web portals, HTML noticeboards, CMS tables, and scanned or text PDFs. 

The Placement Intelligence Agent automates:
- Monitoring and discovery of hiring event notices across targeted institutional portals.
- Deterministic extraction and normalization of company names, roles, compensation (CTC), eligibility criteria (branch, graduation batch, CGPA), and deadlines.
- Bounded recruiter contact intelligence and phone verification without external fabrication.
- Lead qualification matching institutional criteria (e.g., minimum CTC cutoffs and freshness windows).
- Idempotent PostgreSQL persistence with automated schema migrations, snapshot immutability, and change-detection alerting.

## 2. Capabilities & Components

- **Source Discovery & Ingestion**: Bounded web crawler supporting static HTML, JavaScript rendering (Playwright), and PDF document parsing.
- **Extraction & Normalization**: Structural regex extraction, company name sanitization, compensation parsing (LPA, stipends), and branch/role classification.
- **Business Rules Qualification**: Freshness evaluation (15-day window) and branch-family eligibility. CSE covers computing branches (CSE, IT, AI&DS, AIML, cybersecurity, data science); ECE covers electronics branches (ECE, EEE, EIE, E&TC, instrumentation, VLSI). CTC is reported but not used as a qualification filter.
- **Contact Intelligence & Verification**: Structured telephone extraction with country code standardization, verification state tracking, and confidence scoring.
- **Pipeline Orchestration**: LangGraph-inspired stateful pipeline (`src/orchestration/pipeline.py`) coordinating discovery through persistence.
- **Persistence & Auditing**: PostgreSQL relational backend via SQLAlchemy (asyncpg) with Alembic schema versioning, source-truth immutability, and append-only audit logging.
- **REST API**: FastAPI service exposing leads, stats, health checks, alerts, and CSV exports.
- **Analytics Dashboard**: Streamlit web dashboard (`src/dashboard/app.py`) for outreach lead exploration and source telemetry.
- **Goal-aligned outreach list**: companies from other colleges that hire CSE/ECE students, plus recent public off-campus drives, with CTC reported and missing data kept in a review list instead of being assumed.

## 3. Technology Stack

- **Runtime**: Python 3.11+
- **Web API**: FastAPI, Uvicorn
- **Database**: PostgreSQL 15+, SQLAlchemy 2.0 (asyncpg), Alembic
- **Testing & SQLite**: pytest, pytest-asyncio, aiosqlite
- **Crawling & Scraping**: Crawlee, Playwright, HTTPX, BeautifulSoup4
- **Document Processing**: pypdf, python-dateutil
- **UI Dashboard**: Streamlit, Pandas
- **Containers**: Docker, Docker Compose

## 4. Setup & Installation

### Prerequisites
- Python 3.11 or higher
- PostgreSQL 15+ (local or via Docker)

### Installation
1. Clone the repository and navigate to the project root:
   ```bash
   git clone https://github.com/Giresh-458/IIITS-Placements.git
   cd IIITS-Placements
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Linux/macOS:
   source .venv/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   playwright install --with-deps chromium
   ```

4. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` to configure your PostgreSQL credentials, Ollama endpoint, and crawl budget limits.

## 5. Configuration & Environment Variables

Key settings configured via `.env` (referenced in `.env.example`):

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy async connection string | `postgresql+asyncpg://user:password@localhost:5432/placement_db` |
| `POSTGRES_USER` | PostgreSQL database user | `user` |
| `POSTGRES_PASSWORD` | PostgreSQL user password | `password` |
| `POSTGRES_DB` | PostgreSQL database name | `placement_db` |
| `SCHEDULER_INTERVAL_SECONDS` | Pipeline refresh interval (default 6 hours) | `21600` |
| `ENABLE_SCHEDULED_CRAWLS` | Run the pipeline on a schedule | `true` |
| `OFFCAMPUS_SOURCES_FILE` | Optional path to the off-campus source config | `config/offcampus_sources.json` |
| `RECENT_EVENT_DAYS_WINDOW` | Freshness window for event qualification (days) | `15` |
| `OFFCAMPUS_RECENT_DAYS` | Recent off-campus RSS window (days) | `14` |
| `MAX_RUNTIME_SECONDS` | Maximum crawl execution budget | `3600` |
| `OLLAMA_ENDPOINT` | Local Ollama LLM service endpoint | `http://localhost:11434` |
| `OLLAMA_MODEL` | LLM model for extraction assistance | `llama3` |

## 6. Database Migrations

Apply Alembic migrations to set up or update the PostgreSQL database schema:

```bash
# Upgrade to head schema
alembic upgrade head

# Downgrade to base schema
alembic downgrade base
```

## 7. Running the Application

### Running the API
```bash
uvicorn src.app.main:app --host 0.0.0.0 --port 8000 --reload
```
API endpoints documentation will be available at `http://localhost:8000/docs`.

The minimal company-card UI is served at `http://localhost:8000/ui` (and `/`). It reads
`/outreach/companies`, includes a light/dark theme toggle, and has All / With package
filters.

### Public card site and automatic refresh

The card UI is published with GitHub Pages by
`.github/workflows/refresh-and-deploy.yml`:

- Runs the pipeline on a 6-hour schedule and on `workflow_dispatch`.
- Uses a PostgreSQL 18 service with Alembic migrations for the verification run.
- Builds a static `site/` from `artifacts/outreach_companies.json`.
- Deploys it to `https://giresh-458.github.io/IIITS-Placements/`.

Enable **Settings → Pages → Build and deployment → GitHub Actions** once in the
repository; afterward the schedule updates the public site without a server.

### Running the Dashboard
```bash
streamlit run src/dashboard/app.py
```

### Current execution paths (important)

There are two execution surfaces. They are not yet accepted as interchangeable:

- The standalone scripts listed below exchange JSON artifacts under `artifacts/`.
- `src/orchestration/pipeline.py` defines the orchestrated path. It is runnable through `scripts/run_pipeline.py run`, which executes every stage and writes a stage-level acceptance report to `artifacts/pipeline_acceptance.md`.

Run an end-to-end acceptance pass with:

```bash
python scripts/run_pipeline.py run --require-yield
```

`--require-yield` makes the acceptance verdict fail when the run produces no extracted candidates, no consolidated leads, or no persisted leads. The command exits non-zero when any stage check fails.

The standalone scripts remain supported for stage-level debugging. A successful standalone script or a single orchestrator unit test is not, by itself, end-to-end certification. A detailed code-level inventory is maintained in [`docs/repository_map.md`](docs/repository_map.md), and the live certification record is in [`docs/E2E_CERTIFICATION.md`](docs/E2E_CERTIFICATION.md).

### Outreach company list

Batch 8 also writes the goal-aligned company list:

- `artifacts/outreach_companies.json` / `.csv` — companies from other colleges that
  hire CSE or ECE students, plus recent public off-campus drives, grouped across
  sources with drives, CTC, branches, freshness, and contact routes. CTC is
  reported but is not a qualification cutoff.
- `artifacts/outreach_review.json` — events that do not qualify, with reasons such
  as missing branches or a non-target branch.

Off-campus discovery uses the dated public RSS/archive sources in
`config/offcampus_sources.json`, currently **FreshersNow** (off-campus category,
pages 1–4) and **OffCampusJobs4U** (RSS + 2026/2027 archive pages). Closed drives,
drives past their deadline, walk-ins, and internships are skipped. Add or disable
a source by editing that JSON file; no code change is required. LinkedIn posts are
not scraped: they usually expose only relative ages and many omit the drive date.
Set `OFFCAMPUS_RECENT_DAYS` to control the recency window. The pipeline refreshes
every 6 hours by default, and the card page polls the API every 60 seconds.

Missing values are never assumed. API endpoints are `GET /outreach/companies`,
`GET /outreach/review`, and `GET /outreach/companies/export`; the dashboard has an
**Outreach Companies** tab. See [`docs/OUTREACH_WORKFLOW.md`](docs/OUTREACH_WORKFLOW.md).


### Standalone script inventory

| Purpose | Entry point | Main output or behavior |
|---|---|---|
| Verify source portals and refresh the crawl seed registry | `python scripts/verify_sources.py` | Writes `artifacts/crawl_seed_registry.json` |
| Crawl configured seed pages | `python run_crawler.py` | Writes `artifacts/discovered_events.json` and `artifacts/crawl_telemetry.json` |
| Rehydrate source evidence and recover event fields | `python run_recovery.py` | Writes recovered extractions, normalized events, evidence audit, and recovery telemetry |
| Normalize recovered extractions | `python run_normalization.py` | Reads `recovered_event_extractions.json` and writes `normalized_hiring_events.json` |
| Apply business qualification and produce a report | `python run_batch_6.py` | Writes `classified_events.json` and a Batch 6 report |
| Discover and verify recruiter contacts | `python run_batch_7.py` | Writes normalized contacts and Batch 7 artifacts |
| Consolidate outreach leads and contacts | `python run_batch_8.py` | Writes outreach lead/contact artifacts and Batch 8 validation output |
| Persist and reconcile the current snapshot | `python run_batch_9.py` | Writes Batch 9 persistence reports; requires the configured database |
| Legacy persistence runner | `python run_batch_10.py` | Also calls `Batch9Ingestion`; it is not currently an independent Change Detection implementation |

`run_classification.py` is an additional legacy classification entry point and is not listed as the preferred runner because its expected result shape differs from the current `apply_business_filters` interface. Use `run_batch_6.py` for the existing Batch 6 report path while that mismatch is reviewed.

Runtime outputs in `artifacts/` are ignored by Git. The two committed registry JSON files are source/configuration inputs and are intentionally retained.

### Repository health and validation tools

- `python scripts/run_pipeline.py validate-config` checks configured crawl budgets and eligibility thresholds.
- `python scripts/run_pipeline.py health` checks database connectivity only; it does not run the crawler or the pipeline.
- `python scripts/run_pipeline.py run [--require-yield]` runs the orchestrated pipeline end-to-end against the configured database and writes `artifacts/pipeline_acceptance.md` plus `artifacts/pipeline_acceptance.json`.
- `python run_validation.py` validates the available source registry, discovered-event, and crawl-telemetry artifacts. It reports recorded telemetry but does not fabricate a crawler exit code or claim browser tests were run.
- `python run_final_tests.py` runs the default pytest suite and returns pytest's exit code. It does not execute a persistence script.

### Docker Deployment
Start API and PostgreSQL services in isolated containers:
```bash
docker compose up -d
```

## 8. Test Suite & Validation

Test counts are deliberately not recorded here because they become stale when a branch changes. Use the current checkout's terminal output as the source of truth.

### Deterministic tests
```bash
python -m pytest tests/deterministic -q
```

### Unit tests
```bash
python -m pytest tests/unit -q
```

### Default test suite
The default pytest configuration excludes tests marked `live_integration`:
```bash
python -m pytest
```
The equivalent repository helper is `python run_final_tests.py`; it propagates the test process exit code and does not run database-ingestion scripts as part of testing.

### Live integration tests
These require the documented live services:
```bash
python -m pytest tests/live_integration -m "live_integration"
```

## 9. Current Known Limitations

- **Execution paths are still separate**: the standalone scripts and the orchestrated path both work, but they have not been accepted as equivalent. The orchestrated path is now runnable via `scripts/run_pipeline.py run` and reports stage-level acceptance; the standalone scripts remain for stage-level debugging.
- **Live infrastructure dependency**: live integration tests require configured services; their actual results must be collected from the environment in which they run.
- **Pipeline acceptance is stage-based**: use the `PIPELINE_ACCEPTANCE` verdict from an actual `run` execution. Unit tests alone do not constitute an end-to-end GO decision.
- **Outreach coverage is still thin**: 35 companies qualify, including 22 recent
  off-campus drives. 30 events remain in review because 26 have no branch data
  and 4 are non-target branches. RGUKT's old T&P URL currently returns 404, so
  package-rich campus entries are temporarily unavailable; the source is not
  silently replaced with stale data.
