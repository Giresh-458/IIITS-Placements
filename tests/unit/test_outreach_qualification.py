from datetime import date

from src.outreach.qualification import (
    build_outreach_companies,
    evaluate_event,
    write_outreach_artifacts,
)

AS_OF = date(2026, 11, 20)


def _event(
    company="Alpha Corp",
    institution="Other College",
    branches=None,
    ctc=10.0,
    event_date="2026-11-18",
    role="Software Engineer",
    role_relevance="TRUE",
    ctc_raw=None,
):
    return {
        "company_name": company,
        "institution": institution,
        "eligible_branches": branches if branches is not None else ["CSE"],
        "ctc": ctc,
        "ctc_raw": ctc_raw if ctc_raw is not None else (f"{ctc} LPA" if ctc is not None else None),
        "event_date": event_date,
        "role": role,
        "event_url": f"https://{institution.lower().replace(' ', '')}.example/drive",
        "event_id": f"{company}-{institution}",
        "canonical_identity": f"{institution}|{company}|{event_date}",
        "business_classification": {"role_relevance": role_relevance},
    }


def _evaluate(event, home="IIIT Sri City"):
    return evaluate_event(event, home, as_of=AS_OF)


def test_cse_qualifies_regardless_of_ctc():
    assert _evaluate(_event(branches=["CSE"], ctc=10.0))["qualified"] is True
    assert _evaluate(_event(branches=["CSE"], ctc=9.99))["qualified"] is True
    assert _evaluate(_event(branches=["CSE"], ctc=None))["qualified"] is True


def test_ece_qualifies_regardless_of_ctc():
    assert _evaluate(_event(branches=["ECE"], ctc=6.5))["qualified"] is True
    assert _evaluate(_event(branches=["ECE"], ctc=6.49))["qualified"] is True
    assert _evaluate(_event(branches=["ECE"], ctc=None))["qualified"] is True


def test_cse_and_ece_fit_are_reported_independently_of_package():
    result = _evaluate(_event(branches=["CSE", "ECE"], ctc=8.0))
    assert result["qualified"] is True
    assert result["cse_fit"] is True
    assert result["ece_fit"] is True


def test_ctc_range_is_reported_but_does_not_block_qualification():
    result = _evaluate(
        _event(
            branches=["ECE"],
            ctc=5.0,
            ctc_raw="₹5.00 – ₹10.00 LPA",
        )
    )
    assert result["qualified"] is True
    assert result["ctc_min_lpa"] == 5.0
    assert result["ctc_max_lpa"] == 10.0


def test_missing_ctc_is_allowed_but_missing_branches_is_review():
    missing_ctc = _evaluate(_event(branches=["CSE"], ctc=None))
    assert missing_ctc["qualified"] is True

    missing_branches = _evaluate(_event(branches=[], ctc=15.0))
    assert missing_branches["qualified"] is False
    assert "MISSING_BRANCHES" in missing_branches["reasons"]


def test_cse_umbrella_branches_qualify():
    for branch in ("IT", "AI_DS", "AIML", "CYBERSECURITY", "DATA_SCIENCE"):
        result = _evaluate(_event(branches=[branch], ctc=None))
        assert result["qualified"] is True, branch
        assert result["cse_fit"] is True, branch


def test_ece_umbrella_branches_qualify():
    for branch in ("EEE", "EIE", "ETC", "INSTRUMENTATION", "VLSI"):
        result = _evaluate(_event(branches=[branch], ctc=None))
        assert result["qualified"] is True, branch
        assert result["ece_fit"] is True, branch


def test_non_target_branch_is_not_qualified():
    result = _evaluate(_event(branches=["MECH"], ctc=15.0))
    assert result["qualified"] is False
    assert "BRANCH_NOT_TARGET" in result["reasons"]


def test_home_institution_and_non_tech_roles_are_excluded():
    home = _evaluate(_event(institution="IIIT Sri City"))
    assert home["qualified"] is False
    assert "HOME_INSTITUTION" in home["reasons"]

    non_tech = _evaluate(_event(role_relevance="FALSE"))
    assert non_tech["qualified"] is False
    assert "NON_TECH_ROLE" in non_tech["reasons"]


def test_same_company_across_colleges_is_one_outreach_row():
    qualified, review = build_outreach_companies(
        [
            _event(company="Alpha Corp", institution="College A", branches=["CSE"], ctc=10.0),
            _event(
                company="Alpha Corp",
                institution="College B",
                branches=["ECE"],
                ctc=7.0,
                event_date="2026-11-10",
            ),
        ],
        home_institution="IIIT Sri City",
        as_of=AS_OF,
    )

    assert len(qualified) == 1
    assert len(review) == 0
    row = qualified[0]
    assert row["company"] == "Alpha Corp"
    assert row["best_ctc_lpa"] == 10.0
    assert len(row["drives"]) == 2
    assert row["most_recent_drive"]["event_date"] == "2026-11-18"
    assert set(row["source_colleges"]) == {"College A", "College B"}


def test_contacts_are_attached_from_candidates_and_verified_records():
    qualified, _ = build_outreach_companies(
        [_event(company="Alpha Corp")],
        contact_candidates=[
            {
                "company_name": "Alpha Corp",
                "company_match_confidence": "HIGH",
                "phone_normalized": "+9112345",
                "contact_role": "DIRECT_HR",
                "verification_state": "REJECTED_WRONG_CONTEXT",
                "source_url": "https://alpha.example/contact",
                "evidence_text": "HR contact",
            }
        ],
        verified_contacts=[
            {
                "company_name": "Alpha Corp",
                "verification_state": "VERIFIED",
                "phone_normalized": "+9199999",
                "contact_role": "TALENT_ACQUISITION",
                "source_url": "https://alpha.example/careers",
                "evidence_text": "Talent Acquisition",
                "confidence": "HIGH",
            }
        ],
        home_institution="IIIT Sri City",
        as_of=AS_OF,
    )

    row = qualified[0]
    assert row["contact_status"] == "VERIFIED_RECRUITMENT_CONTACT"
    assert row["verified_contacts"][0]["phone"] == "+9199999"
    assert row["candidate_contact_routes"][0]["source_url"] == "https://alpha.example/contact"


def test_outreach_artifacts_are_written(tmp_path):
    qualified, review = build_outreach_companies(
        [_event(), _event(company="Beta Corp", branches=["CSE"], ctc=4.0)],
        home_institution="IIIT Sri City",
        as_of=AS_OF,
    )

    paths = write_outreach_artifacts(tmp_path, qualified, review)

    assert (tmp_path / "outreach_companies.json").is_file()
    assert (tmp_path / "outreach_companies.csv").is_file()
    assert (tmp_path / "outreach_review.json").is_file()
    csv_text = (tmp_path / "outreach_companies.csv").read_text(encoding="utf-8")
    assert "Alpha Corp" in csv_text
    assert "Beta Corp" in csv_text
    assert paths["outreach_companies_json"].endswith("outreach_companies.json")
