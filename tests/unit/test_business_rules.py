import pytest
from datetime import datetime
from src.classification.business_rules import classify_event
from src.models.domain import NormalizedHiringEvent

def test_hot_outreach_lead_definition():
    # Only completed campus hiring event within the previous 15 days is HOT.
    # High CTC does not make an event HOT.
    
    # 5 days ago -> HOT
    ev = NormalizedHiringEvent(event_id="1", institution="A", event_date="2026-09-30")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "COMPLETED_RECENT"
    assert res.temporal_status == "HOT_OUTREACH_LEAD"
    assert res.target_fit == "REVIEW"
    
    # Exactly 15 days ago -> HOT
    ev = NormalizedHiringEvent(event_id="2", institution="A", event_date="2026-09-20")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "COMPLETED_RECENT"
    assert res.temporal_status == "HOT_OUTREACH_LEAD"
    assert res.target_fit == "REVIEW"
    
    # 16 days ago -> STALE (FILTERED_OUT)
    ev = NormalizedHiringEvent(event_id="3", institution="A", event_date="2026-09-19")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "COMPLETED_OUTSIDE_15_DAY_WINDOW"
    assert res.temporal_status == "STALE"
    assert res.target_fit == "FILTERED_OUT"
    
    # upcoming event -> ACTIVE
    ev = NormalizedHiringEvent(event_id="4", institution="A", event_date="2026-10-06")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "UPCOMING"
    assert res.temporal_status == "ACTIVE_OPPORTUNITY"
    
    # registration still open -> ACTIVE
    ev = NormalizedHiringEvent(event_id="5", institution="A", registration_deadline="2026-10-06")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "REGISTRATION_OPEN"
    assert res.temporal_status == "ACTIVE_OPPORTUNITY"
    
    # ongoing -> ACTIVE
    ev = NormalizedHiringEvent(event_id="6", institution="A", event_date="2026-10-05")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "ONGOING"
    assert res.temporal_status == "ACTIVE_OPPORTUNITY"
    
    # high CTC + old event -> STALE
    ev = NormalizedHiringEvent(event_id="7", institution="A", event_date="2026-09-01", ctc=15.0, eligible_branches=["CSE"])
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "COMPLETED_OUTSIDE_15_DAY_WINDOW"
    assert res.temporal_status == "STALE"
    
    # high CTC + upcoming event -> NOT HOT, ACTIVE
    ev = NormalizedHiringEvent(event_id="8", institution="A", event_date="2026-10-10", ctc=15.0, eligible_branches=["CSE"])
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "UPCOMING"
    assert res.temporal_status == "ACTIVE_OPPORTUNITY"

def test_branch_qualification_examples():
    # MECH + low CTC + tech role + fresher -> not a target branch -> FILTERED_OUT
    ev = NormalizedHiringEvent(event_id="0", institution="A", eligible_branches=["MECH"], ctc=3.52, role_family="SOFTWARE_ENGINEERING", graduation_year=2026)
    res = classify_event(ev)
    assert res.package_qualification == "NOT_QUALIFIED"
    assert res.target_fit == "FILTERED_OUT"

    # CSE is the computing umbrella.
    for idx, branch in enumerate(("CSE", "IT", "AI_DS", "AIML", "CYBERSECURITY", "DATA_SCIENCE"), start=1):
        for ctc in (9.99, 3.0, None):
            ev = NormalizedHiringEvent(event_id=f"cse-{idx}-{ctc}", institution="A", eligible_branches=[branch], ctc=ctc, role_family="SOFTWARE_ENGINEERING", graduation_year=2026)
            res = classify_event(ev)
            assert res.package_qualification == "QUALIFIED_CSE", (branch, ctc)
            assert res.target_fit == "QUALIFIED", (branch, ctc)

    # ECE is the electronics umbrella.
    for idx, branch in enumerate(("ECE", "EEE", "EIE", "ETC", "INSTRUMENTATION", "VLSI"), start=1):
        for ctc in (6.49, 3.0, None):
            ev = NormalizedHiringEvent(event_id=f"ece-{idx}-{ctc}", institution="A", eligible_branches=[branch], ctc=ctc, role_family="SOFTWARE_ENGINEERING", graduation_year=2026)
            res = classify_event(ev)
            assert res.package_qualification == "QUALIFIED_ECE", (branch, ctc)
            assert res.target_fit == "QUALIFIED", (branch, ctc)

    # CSE + ECE are both reported when both are eligible.
    ev = NormalizedHiringEvent(event_id="both", institution="A", eligible_branches=["CSE", "ECE"], ctc=3.0, role_family="SOFTWARE_ENGINEERING", graduation_year=2026)
    res = classify_event(ev)
    assert res.package_qualification == "QUALIFIED_CSE_AND_ECE"
    assert res.target_fit == "QUALIFIED"

    # UNKNOWN branch -> package qualification UNKNOWN, not QUALIFIED target fit
    ev = NormalizedHiringEvent(event_id="7", institution="A", eligible_branches=[], ctc=20.0, role_family="SOFTWARE_ENGINEERING", graduation_year=2026)
    res = classify_event(ev)
    assert res.package_qualification == "UNKNOWN"
    assert res.target_fit == "REVIEW"

def test_unknown_evidence_is_not_true():
    # role = UNKNOWN -> technology relevance = UNKNOWN
    ev = NormalizedHiringEvent(event_id="1", institution="A", role_family="UNKNOWN")
    assert classify_event(ev).role_relevance == "UNKNOWN"
    
    # batch = UNKNOWN -> fresher scope = UNKNOWN
    ev = NormalizedHiringEvent(event_id="2", institution="A")
    assert classify_event(ev).fresher_scope == "UNKNOWN"

def test_past_registration_deadline_unknown_event_date():
    # registration_deadline < today AND event_date = UNKNOWN -> UNKNOWN currentness, NOT COMPLETED
    ev = NormalizedHiringEvent(event_id="1", institution="A", registration_deadline="2026-09-01")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.currentness == "UNKNOWN"
    assert res.temporal_status == "UNKNOWN"
    assert res.target_fit == "REVIEW"

def test_adversarial_business_tests():
    # unknown branch + high CTC -> UNKNOWN package qual
    ev = NormalizedHiringEvent(event_id="1", institution="A", ctc=20.0, eligible_branches=[])
    assert classify_event(ev).package_qualification == "UNKNOWN"
    
    # unknown role + active date
    ev = NormalizedHiringEvent(event_id="2", institution="A", event_date="2026-10-06", role_family="UNKNOWN")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.role_relevance == "UNKNOWN"
    assert res.currentness == "UPCOMING"
    assert res.temporal_status == "ACTIVE_OPPORTUNITY"
    
    # low CTC + recent completed event -> branch-qualified; missing role keeps it in review
    ev = NormalizedHiringEvent(event_id="3", institution="A", ctc=3.0, eligible_branches=["CSE"], event_date="2026-09-30")
    res = classify_event(ev, as_of=datetime(2026, 10, 5))
    assert res.package_qualification == "QUALIFIED_CSE"
    assert res.currentness == "COMPLETED_RECENT"
    assert res.temporal_status == "HOT_OUTREACH_LEAD"
    assert res.target_fit == "REVIEW"



def test_default_as_of_uses_current_date_for_temporal_classification(monkeypatch):
    from src.classification import business_rules

    # A fixed test clock makes the regression deterministic: a 10 October event
    # must be recently completed on 13 October, not marked as upcoming.
    monkeypatch.setattr(
        business_rules,
        "current_as_of_date",
        lambda: datetime(2026, 10, 13),
    )
    ev = NormalizedHiringEvent(
        event_id="transenergy",
        institution="AAA College of Engineering & Technology",
        company_name="Transenergy Pvt. Ltd.",
        event_date="2026-10-10",
        role_family="UNKNOWN",
        campus_mode="UNKNOWN",
    )

    result = business_rules.classify_event(ev)

    assert result.currentness == "COMPLETED_RECENT"
    assert result.temporal_status == "HOT_OUTREACH_LEAD"
    # Missing role, branch/batch, and CTC data should keep the record in review.
    assert result.target_fit == "REVIEW"


def test_freshness_window_comes_from_settings(monkeypatch):
    from src.config.settings import settings

    monkeypatch.setattr(settings.eligibility, "recent_event_days_window", 30)

    old_event = NormalizedHiringEvent(
        event_id="window",
        institution="A",
        event_date="2026-10-05",
    )
    result = classify_event(old_event, as_of=datetime(2026, 10, 25))
    assert result.temporal_status == "HOT_OUTREACH_LEAD"

