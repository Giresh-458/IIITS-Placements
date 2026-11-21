import json

from scripts import run_pipeline


def _write_supporting_artifacts(root):
    artifacts = root / "artifacts"
    artifacts.mkdir(exist_ok=True)
    (artifacts / "batch_8_final_validation.md").write_text(
        "BATCH 8 = PASS\n", encoding="utf-8"
    )
    (artifacts / "normalized_contacts.json").write_text("[]", encoding="utf-8")
    (artifacts / "outreach_companies.json").write_text("[]", encoding="utf-8")


def _complete_state(**overrides):
    state = {
        "run_id": "run_test",
        "terminal_status": "SUCCESS",
        "errors": [],
        "warnings": [],
        "snapshot_id": "snap_test",
        "consolidated_leads": [{"canonical_event_id": "event-1"}],
        "persistence_result": {"status": "SUCCESS"},
        "extraction_telemetry": {"pages_examined": 10, "candidates_found": 2},
        "telemetry": {
            "sources_attempted": 3,
            "sources_succeeded": 3,
            "urls_fetched": 10,
            "extraction_candidates": 2,
            "normalized_events": 2,
            "qualified_events": 1,
            "rejected_events": 1,
            "evidence_records": 2,
            "evidence_events_without_records": 0,
            "consolidated_leads": 1,
            "batch_8_telemetry": {"exceptions": 0},
            "persistence_inserts": 1,
            "persistence_updates": 0,
            "persistence_unchanged": 0,
            "alerts_generated": 1,
            "total_duration_seconds": 1.0,
        },
    }
    state.update(overrides)
    return state


def _check_status(checks, stage):
    return next(check["status"] for check in checks if check["stage"] == stage)


def test_acceptance_checks_pass_with_complete_evidence(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _write_supporting_artifacts(tmp_path)

    checks = run_pipeline._acceptance_checks(
        _complete_state(), snapshot_lead_count=1, require_yield=True
    )

    assert {check["status"] for check in checks} == {"PASS"}


def test_acceptance_detects_persistence_count_mismatch(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _write_supporting_artifacts(tmp_path)

    checks = run_pipeline._acceptance_checks(
        _complete_state(), snapshot_lead_count=0, require_yield=True
    )

    assert _check_status(checks, "PERSISTENCE") == "FAIL"


def test_require_yield_rejects_an_empty_run(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _write_supporting_artifacts(tmp_path)
    state = _complete_state(
        consolidated_leads=[],
        extraction_telemetry={"pages_examined": 10, "candidates_found": 0},
    )
    state["telemetry"].update(
        {
            "extraction_candidates": 0,
            "normalized_events": 0,
            "qualified_events": 0,
            "rejected_events": 0,
            "evidence_records": 0,
            "consolidated_leads": 0,
        }
    )

    checks = run_pipeline._acceptance_checks(state, snapshot_lead_count=0, require_yield=True)

    assert _check_status(checks, "YIELD") == "FAIL"
    assert _check_status(checks, "EXTRACTION") == "PASS"


def test_acceptance_allows_expected_normalization_deduplication(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _write_supporting_artifacts(tmp_path)
    state = _complete_state()
    state["telemetry"]["extraction_candidates"] = 3

    checks = run_pipeline._acceptance_checks(state, snapshot_lead_count=1, require_yield=True)

    assert _check_status(checks, "NORMALIZATION") == "PASS"


def test_acceptance_rejects_total_normalization_loss(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _write_supporting_artifacts(tmp_path)
    state = _complete_state()
    state["extraction_telemetry"] = {"pages_examined": 1, "candidates_found": 2}
    state["telemetry"].update(
        {
            "extraction_candidates": 2,
            "normalized_events": 0,
            "qualified_events": 0,
            "rejected_events": 0,
        }
    )

    checks = run_pipeline._acceptance_checks(state, snapshot_lead_count=1, require_yield=True)

    assert _check_status(checks, "NORMALIZATION") == "FAIL"


def test_acceptance_rejects_quarantined_malformed_events(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _write_supporting_artifacts(tmp_path)
    state = _complete_state(
        errors=[{"stage": "NORMALIZATION", "error": "Malformed event quarantined: bad record"}]
    )

    checks = run_pipeline._acceptance_checks(state, snapshot_lead_count=1, require_yield=True)

    assert _check_status(checks, "NORMALIZATION") == "FAIL"


def test_acceptance_report_records_hold_verdict(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _write_supporting_artifacts(tmp_path)
    state = _complete_state(errors=[{"stage": "PERSISTENCE", "error": "boom"}])

    checks = run_pipeline._acceptance_checks(state, snapshot_lead_count=1, require_yield=True)
    verdict = run_pipeline._write_acceptance_report(state, checks, require_yield=True)

    assert verdict == "HOLD"
    assert "PIPELINE_ACCEPTANCE = HOLD" in (
        tmp_path / "artifacts" / "pipeline_acceptance.md"
    ).read_text(encoding="utf-8")
    machine_report = json.loads(
        (tmp_path / "artifacts" / "pipeline_acceptance.json").read_text(encoding="utf-8")
    )
    assert machine_report["verdict"] == "HOLD"
    assert machine_report["terminal_status"] == "SUCCESS"
