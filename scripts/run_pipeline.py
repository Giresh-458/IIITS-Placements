import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from src.config.settings import settings
from src.storage.database import DatabaseManager


def validate_config() -> int:
    budget = settings.crawl_budget
    eligibility = settings.eligibility
    errors = []

    positive_values = {
        "max_runtime_seconds": budget.max_runtime_seconds,
        "max_urls": budget.max_urls,
        "max_pages_per_source": budget.max_pages_per_source,
        "request_timeout_seconds": budget.request_timeout_seconds,
        "browser_timeout_seconds": budget.browser_timeout_seconds,
        "recent_event_days_window": eligibility.recent_event_days_window,
        "offcampus_recent_days": settings.offcampus_recent_days,
    }
    non_negative_values = {
        "max_depth": budget.max_depth,
        "max_browser_pages": budget.max_browser_pages,
        "max_pdf_pages": budget.max_pdf_pages,
        "max_retries": budget.max_retries,
        "per_domain_delay_seconds": budget.per_domain_delay_seconds,
    }

    for name, value in positive_values.items():
        if value <= 0:
            errors.append(f"{name} must be greater than zero (received {value!r}).")
    for name, value in non_negative_values.items():
        if value < 0:
            errors.append(f"{name} must not be negative (received {value!r}).")

    if not settings.database_url.strip():
        errors.append("DATABASE_URL must not be empty.")
    if not settings.ollama_endpoint.strip():
        errors.append("OLLAMA_ENDPOINT must not be empty.")

    if errors:
        print("CONFIG_VALIDATION = FAIL")
        for error in errors:
            print(f"- {error}")
        return 1

    print("CONFIG_VALIDATION = PASS")
    print(f"max_runtime_seconds = {budget.max_runtime_seconds}")
    print(f"max_urls = {budget.max_urls}")
    print(f"max_pages_per_source = {budget.max_pages_per_source}")
    print(f"max_depth = {budget.max_depth}")
    print(f"max_browser_pages = {budget.max_browser_pages}")
    print(f"max_pdf_pages = {budget.max_pdf_pages}")
    print(f"max_retries = {budget.max_retries}")
    print(f"recent_event_days_window = {eligibility.recent_event_days_window}")
    return 0


async def check_database_health() -> int:
    """Check the configured database connection; do not imply other services ran."""
    manager = DatabaseManager()
    healthy = False
    failure_type = None
    disconnect_failed = False

    try:
        await manager.connect()
        healthy = await manager.check_health()
    except Exception as exc:
        # Deliberately avoid printing connection strings or full driver errors.
        failure_type = type(exc).__name__
    finally:
        try:
            await manager.disconnect()
        except Exception as exc:
            disconnect_failed = True
            print(f"DATABASE_DISCONNECT = FAIL ({type(exc).__name__})")

    if failure_type:
        print(f"DATABASE_CONNECTIVITY = FAIL ({failure_type})")
        return 1
    if healthy and not disconnect_failed:
        print("DATABASE_CONNECTIVITY = PASS")
        return 0
    if not disconnect_failed:
        print("DATABASE_CONNECTIVITY = FAIL")
    return 1


def _read_json(path: str):
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None


def _acceptance_checks(state: dict, snapshot_lead_count: int, require_yield: bool):
    telemetry = state.get("telemetry", {})
    extraction = state.get("extraction_telemetry", {})
    consolidated = state.get("consolidated_leads") or []
    persistence = state.get("persistence_result") or {}
    batch_8_telemetry = telemetry.get("batch_8_telemetry") or {}

    batch_8_report_path = Path("artifacts/batch_8_final_validation.md")
    batch_8_report = (
        batch_8_report_path.read_text(encoding="utf-8")
        if batch_8_report_path.is_file()
        else ""
    )
    normalized_contacts = _read_json("artifacts/normalized_contacts.json")
    outreach_companies = _read_json("artifacts/outreach_companies.json")

    checks = []

    def add(stage: str, passed: bool, detail: str) -> None:
        checks.append({"stage": stage, "status": "PASS" if passed else "FAIL", "detail": detail})

    candidates = telemetry.get("extraction_candidates", 0)
    normalized = telemetry.get("normalized_events", 0)
    qualified = telemetry.get("qualified_events", 0)
    rejected = telemetry.get("rejected_events", 0)

    add(
        "DISCOVERY",
        telemetry.get("sources_attempted", 0) > 0,
        f"{telemetry.get('sources_attempted', 0)} crawlable source(s) selected",
    )
    add(
        "CRAWLING",
        telemetry.get("sources_succeeded", 0) > 0,
        f"{telemetry.get('sources_succeeded', 0)}/{telemetry.get('sources_attempted', 0)} source(s) produced pages; "
        f"{telemetry.get('urls_fetched', 0)} URL(s) fetched",
    )
    add(
        "EXTRACTION",
        extraction.get("pages_examined", 0) > 0,
        f"{extraction.get('pages_examined', 0)} page(s) examined; {candidates} candidate(s) found",
    )
    add(
        "NORMALIZATION",
        normalized <= candidates
        and (candidates == 0 or normalized > 0)
        and not any("Malformed event quarantined" in str(error) for error in state.get("errors") or []),
        f"{normalized} normalized event(s) from {candidates} candidate(s); "
        f"{candidates - normalized} duplicate(s) collapsed",
    )
    add(
        "QUALIFICATION",
        qualified + rejected == normalized,
        f"{qualified} qualified, {rejected} rejected of {normalized}",
    )
    add(
        "EVIDENCE",
        telemetry.get("evidence_events_without_records", 0) == 0,
        f"{telemetry.get('evidence_records', 0)} evidence record(s); "
        f"{telemetry.get('evidence_events_without_records', 0)} event(s) without evidence",
    )
    add(
        "CONTACT_INTELLIGENCE",
        isinstance(normalized_contacts, list),
        f"Batch 7 output present with {len(normalized_contacts or [])} normalized contact(s)",
    )
    add(
        "CONSOLIDATION",
        "BATCH 8 = PASS" in batch_8_report
        and batch_8_telemetry.get("exceptions", 1) == 0,
        f"{len(consolidated)} outreach lead(s); Batch 8 exceptions = "
        f"{batch_8_telemetry.get('exceptions', 'unknown')}",
    )
    add(
        "OUTREACH",
        isinstance(outreach_companies, list),
        f"{len(outreach_companies or [])} company(ies) with CSE/ECE branch eligibility",
    )
    add(
        "PERSISTENCE",
        bool(state.get("snapshot_id"))
        and persistence.get("status") == "SUCCESS"
        and snapshot_lead_count == len(consolidated),
        f"snapshot {state.get('snapshot_id')} persisted {snapshot_lead_count} lead(s) "
        f"matching {len(consolidated)} consolidated lead(s)",
    )
    add(
        "STATE",
        state.get("terminal_status") == "SUCCESS" and not state.get("errors"),
        f"terminal_status={state.get('terminal_status')}, errors={len(state.get('errors') or [])}",
    )
    if require_yield:
        add(
            "YIELD",
            candidates > 0 and len(consolidated) > 0 and snapshot_lead_count > 0,
            f"{candidates} candidate(s), {len(consolidated)} lead(s), {snapshot_lead_count} persisted",
        )

    return checks


def _write_acceptance_report(state: dict, checks: list, require_yield: bool) -> str:
    passed = all(check["status"] == "PASS" for check in checks)
    verdict = "PASS" if passed else "HOLD"
    telemetry = state.get("telemetry", {})
    rows = "\n".join(
        f"| {check['stage']} | {check['status']} | {check['detail']} |" for check in checks
    )
    warnings = "\n".join(f"- {warning}" for warning in state.get("warnings") or []) or "- None"
    errors = "\n".join(str(error) for error in state.get("errors") or []) or "- None"

    report = f"""# Pipeline Acceptance

Generated: {datetime.now(timezone.utc).isoformat()}
Run ID: {state.get('run_id')}
Database backend: {settings.database_url.split('@')[-1] if '@' in settings.database_url else settings.database_url}
Require yield: {require_yield}

## Stage Acceptance

| Stage | Status | Evidence |
|---|---|---|
{rows}

## Telemetry

- Sources attempted: {telemetry.get('sources_attempted', 0)}
- Sources succeeded: {telemetry.get('sources_succeeded', 0)}
- URLs fetched: {telemetry.get('urls_fetched', 0)}
- Extraction candidates: {telemetry.get('extraction_candidates', 0)}
- Normalized events: {telemetry.get('normalized_events', 0)}
- Qualified events: {telemetry.get('qualified_events', 0)}
- Rejected events: {telemetry.get('rejected_events', 0)}
- Evidence records: {telemetry.get('evidence_records', 0)}
- Consolidated leads: {telemetry.get('consolidated_leads', 0)}
- Persistence inserts/updates/unchanged: {telemetry.get('persistence_inserts', 0)}/{telemetry.get('persistence_updates', 0)}/{telemetry.get('persistence_unchanged', 0)}
- Alerts generated: {telemetry.get('alerts_generated', 0)}
- Duration seconds: {telemetry.get('total_duration_seconds', 0)}

## Warnings

{warnings}

## Errors

{errors}

## Status

PIPELINE_ACCEPTANCE = {verdict}
"""
    output_path = Path("artifacts/pipeline_acceptance.md")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")

    machine_report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_id": state.get("run_id"),
        "terminal_status": state.get("terminal_status"),
        "verdict": verdict,
        "require_yield": require_yield,
        "checks": checks,
        "telemetry": telemetry,
        "warnings": state.get("warnings") or [],
        "errors": state.get("errors") or [],
    }
    Path("artifacts/pipeline_acceptance.json").write_text(
        json.dumps(machine_report, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    return verdict


async def run_pipeline(sources_file: str | None, require_yield: bool) -> int:
    from sqlalchemy import func, select

    from src.orchestration.pipeline import PipelineOrchestrator
    from src.storage.models.outreach import OutreachLead

    sources = None
    if sources_file:
        sources = _read_json(sources_file)
        if not isinstance(sources, list):
            print(f"SOURCES_FILE = FAIL ({sources_file} is not a JSON list)")
            return 1

    manager = DatabaseManager()
    try:
        await manager.connect()
        if not await manager.check_health():
            print("DATABASE_CONNECTIVITY = FAIL")
            return 1

        from src.collectors.offcampus import collect_offcampus_candidates

        state = await PipelineOrchestrator(
            manager, offcampus_collector=collect_offcampus_candidates
        ).run(sources=sources)

        snapshot_lead_count = 0
        snapshot_id = state.get("snapshot_id")
        if snapshot_id:
            async with manager.session_maker() as session:
                snapshot_lead_count = (
                    await session.scalar(
                        select(func.count())
                        .select_from(OutreachLead)
                        .where(OutreachLead.snapshot_id == snapshot_id)
                    )
                    or 0
                )
    finally:
        await manager.disconnect()

    checks = _acceptance_checks(state, snapshot_lead_count, require_yield)
    verdict = _write_acceptance_report(state, checks, require_yield)

    print(f"PIPELINE_RUN_ID = {state.get('run_id')}")
    print(f"PIPELINE_TERMINAL_STATUS = {state.get('terminal_status')}")
    print(f"PIPELINE_ACCEPTANCE = {verdict}")
    print("ACCEPTANCE_REPORT = artifacts/pipeline_acceptance.md")
    return 0 if verdict == "PASS" else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Placement Intelligence repository health, configuration, and pipeline commands"
    )
    parser.add_argument(
        "command",
        choices=["health", "validate-config", "run"],
        help=(
            "Check database connectivity, validate configured budgets, or run the "
            "orchestrated pipeline end-to-end"
        ),
    )
    parser.add_argument(
        "--sources-file",
        help="Optional JSON list of discovery sources used instead of artifacts/crawl_seed_registry.json",
    )
    parser.add_argument(
        "--require-yield",
        action="store_true",
        help="Require at least one extracted candidate, consolidated lead, and persisted lead",
    )
    args = parser.parse_args(argv)

    if args.command == "health":
        return asyncio.run(check_database_health())
    if args.command == "run":
        return asyncio.run(run_pipeline(args.sources_file, args.require_yield))
    return validate_config()


if __name__ == "__main__":
    raise SystemExit(main())
