"""Outreach qualification for the placement-intelligence goal.

The goal is to identify companies that visited OTHER colleges and that are
contactable for CSE/ECE placements at the configured minimum packages.

Rules implemented here:
- Exclude the home institution.
- Keep known non-technical roles out of the qualified list.
- CSE requires an explicit CSE branch (or ALL_BRANCHES) and CTC >= CSE_MIN_LPA.
- ECE requires an explicit ECE branch (or ALL_BRANCHES) and CTC >= ECE_MIN_LPA.
- Missing CTC or missing branches is not assumed; it goes to the review list.
- Date is not used as a hard filter; it is reported as freshness so older but
  real drives remain visible instead of being silently discarded.
"""

import csv
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.config.settings import settings

_LEGAL_SUFFIXES = re.compile(
    r"\b(?:pvt|private|limited|ltd|llp|inc|incorporated|corp|corporation|company)\b\.?",
    re.IGNORECASE,
)


def canonical_company_key(name: str) -> str:
    value = (name or "").upper()
    value = _LEGAL_SUFFIXES.sub(" ", value)
    value = re.sub(r"[^A-Z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip() or "UNKNOWN"


def _branches(event: Dict[str, Any]) -> List[str]:
    return sorted(
        {
            str(branch).upper().strip()
            for branch in (event.get("eligible_branches") or [])
            if str(branch).strip()
        }
    )


def _ctc(event: Dict[str, Any]) -> Optional[float]:
    value = event.get("ctc")
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _ctc_values(event: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    """Return (minimum, maximum) advertised CTC; qualification uses the minimum."""
    raw = str(event.get("ctc_raw") or "")

    range_match = re.search(
        r"([\d.]+)\s*(?:LPA|Lakhs?)?\s*(?:[-–—]|to)\s*"
        r"(?:INR|Rs\.?|₹)?\s*([\d.]+)\s*(?:LPA|Lakhs?)",
        raw,
        re.IGNORECASE,
    )
    if range_match:
        first, second = float(range_match.group(1)), float(range_match.group(2))
        return min(first, second), max(first, second)

    values = []
    for value in re.findall(r"([\d.]+)\s*(?:LPA|Lakhs?)", raw, re.IGNORECASE):
        try:
            values.append(float(value))
        except ValueError:
            continue
    single = _ctc(event)
    if values:
        return min(values), max(values)
    return single, single


def _event_date(event: Dict[str, Any]) -> Optional[date]:
    raw = event.get("event_date")
    if not raw:
        return None
    try:
        return datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def freshness_label(days_since: Optional[int]) -> str:
    if days_since is None:
        return "UNKNOWN_DATE"
    if days_since < 0:
        return "UPCOMING"
    if days_since <= 15:
        return "RECENT_15D"
    if days_since <= 30:
        return "RECENT_30D"
    if days_since <= 90:
        return "RECENT_90D"
    return "OLDER"


def evaluate_event(
    event: Dict[str, Any],
    home_institution: str,
    cse_min_lpa: float,
    ece_min_lpa: float,
    as_of: Optional[date] = None,
) -> Dict[str, Any]:
    as_of = as_of or date.today()
    institution = str(event.get("institution") or "")
    branches = _branches(event)
    ctc_min, ctc_max = _ctc_values(event)
    role_relevance = (
        (event.get("business_classification") or {}).get("role_relevance") or "UNKNOWN"
    )
    event_day = _event_date(event)
    days_since = (as_of - event_day).days if event_day else None

    reasons: List[str] = []
    blocking_reasons: List[str] = []
    company = str(event.get("company_name") or "").strip()

    if home_institution and home_institution.lower() in institution.lower():
        reasons.append("HOME_INSTITUTION")
        blocking_reasons.append("HOME_INSTITUTION")
    if not company or canonical_company_key(company) == "UNKNOWN":
        reasons.append("COMPANY_MISSING")
        blocking_reasons.append("COMPANY_MISSING")

    has_cse = "CSE" in branches or "ALL_BRANCHES" in branches
    has_ece = "ECE" in branches or "ALL_BRANCHES" in branches

    if not branches:
        reasons.append("MISSING_BRANCHES")
        blocking_reasons.append("MISSING_BRANCHES")
    elif not has_cse and not has_ece:
        reasons.append("BRANCH_NOT_TARGET")
        blocking_reasons.append("BRANCH_NOT_TARGET")

    if ctc_min is None:
        reasons.append("MISSING_CTC")
        blocking_reasons.append("MISSING_CTC")
    else:
        if has_cse and ctc_min < cse_min_lpa:
            reasons.append("BELOW_CSE_THRESHOLD")
        if has_ece and ctc_min < ece_min_lpa:
            reasons.append("BELOW_ECE_THRESHOLD")

    if role_relevance == "FALSE":
        reasons.append("NON_TECH_ROLE")
        blocking_reasons.append("NON_TECH_ROLE")

    cse_fit = has_cse and ctc_min is not None and ctc_min >= cse_min_lpa
    ece_fit = has_ece and ctc_min is not None and ctc_min >= ece_min_lpa
    qualified = not blocking_reasons and (cse_fit or ece_fit)

    return {
        "company": company or "UNKNOWN",
        "canonical_company": canonical_company_key(company),
        "institution": institution,
        "role": event.get("role"),
        "role_relevance": role_relevance,
        "branches": branches,
        "ctc_lpa": ctc_min,
        "ctc_min_lpa": ctc_min,
        "ctc_max_lpa": ctc_max,
        "event_date": event_day.isoformat() if event_day else None,
        "days_since_event": days_since,
        "freshness": freshness_label(days_since),
        "cse_fit": cse_fit,
        "ece_fit": ece_fit,
        "qualified": qualified,
        "reasons": reasons,
        "blocking_reasons": blocking_reasons,
        "event_url": event.get("event_url"),
        "event_id": event.get("event_id"),
        "canonical_event_id": event.get("canonical_identity") or event.get("event_id"),
    }


def _contact_indexes(
    contact_candidates: Iterable[Dict[str, Any]],
    verified_contacts: Iterable[Dict[str, Any]],
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[Dict[str, Any]]]]:
    routes: Dict[str, List[Dict[str, Any]]] = {}
    verified: Dict[str, List[Dict[str, Any]]] = {}

    for candidate in contact_candidates or []:
        company_key = canonical_company_key(candidate.get("company_name") or "")
        if company_key == "UNKNOWN":
            continue
        if str(candidate.get("company_match_confidence") or "").upper() != "HIGH":
            continue
        route = {
            "phone": candidate.get("phone_normalized") or candidate.get("phone_raw"),
            "person_name": candidate.get("person_name"),
            "contact_role": candidate.get("contact_role"),
            "verification_state": candidate.get("verification_state"),
            "source_url": candidate.get("source_url"),
            "evidence_text": candidate.get("evidence_text"),
        }
        fingerprint = (
            route["phone"],
            route["contact_role"],
            route["source_url"],
        )
        bucket = routes.setdefault(company_key, [])
        if fingerprint not in {
            (item["phone"], item["contact_role"], item["source_url"]) for item in bucket
        }:
            bucket.append(route)

    for contact in verified_contacts or []:
        company_key = canonical_company_key(contact.get("company_name") or "")
        if company_key == "UNKNOWN":
            continue
        if str(contact.get("verification_state") or "").upper() != "VERIFIED":
            continue
        verified.setdefault(company_key, []).append(
            {
                "phone": contact.get("phone_normalized") or contact.get("phone_raw"),
                "person_name": contact.get("person_name"),
                "contact_role": contact.get("contact_role"),
                "source_url": contact.get("source_url"),
                "evidence_text": contact.get("evidence_text"),
                "confidence": contact.get("confidence"),
            }
        )

    return routes, verified


def build_outreach_companies(
    events: Iterable[Dict[str, Any]],
    contact_candidates: Optional[Iterable[Dict[str, Any]]] = None,
    verified_contacts: Optional[Iterable[Dict[str, Any]]] = None,
    company_discovery_status: Optional[Dict[str, str]] = None,
    home_institution: Optional[str] = None,
    cse_min_lpa: Optional[float] = None,
    ece_min_lpa: Optional[float] = None,
    as_of: Optional[date] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    home_institution = home_institution if home_institution is not None else settings.home_institution
    cse_min_lpa = (
        cse_min_lpa
        if cse_min_lpa is not None
        else settings.eligibility.cse_min_lpa
    )
    ece_min_lpa = (
        ece_min_lpa
        if ece_min_lpa is not None
        else settings.eligibility.ece_min_lpa
    )
    company_discovery_status = company_discovery_status or {}

    routes_by_company, verified_by_company = _contact_indexes(
        contact_candidates or [], verified_contacts or []
    )

    grouped: Dict[str, Dict[str, Any]] = {}
    review: List[Dict[str, Any]] = []

    for event in events:
        evaluation = evaluate_event(
            event, home_institution, cse_min_lpa, ece_min_lpa, as_of
        )
        company_key = evaluation["canonical_company"]
        drive = {
            "source_college": evaluation["institution"],
            "event_date": evaluation["event_date"],
            "days_since_event": evaluation["days_since_event"],
            "freshness": evaluation["freshness"],
            "role": evaluation["role"],
            "ctc_lpa": evaluation["ctc_min_lpa"],
            "ctc_min_lpa": evaluation["ctc_min_lpa"],
            "ctc_max_lpa": evaluation["ctc_max_lpa"],
            "branches": evaluation["branches"],
            "event_url": evaluation["event_url"],
            "cse_fit": evaluation["cse_fit"],
            "ece_fit": evaluation["ece_fit"],
        }

        if not evaluation["qualified"]:
            review.append(
                {
                    "company": evaluation["company"],
                    "source_college": evaluation["institution"],
                    "event_date": evaluation["event_date"],
                    "days_since_event": evaluation["days_since_event"],
                    "freshness": evaluation["freshness"],
                    "role": evaluation["role"],
                    "ctc_lpa": evaluation["ctc_min_lpa"],
                    "ctc_min_lpa": evaluation["ctc_min_lpa"],
                    "ctc_max_lpa": evaluation["ctc_max_lpa"],
                    "branches": evaluation["branches"],
                    "cse_fit": evaluation["cse_fit"],
                    "ece_fit": evaluation["ece_fit"],
                    "reasons": evaluation["reasons"],
                    "event_url": evaluation["event_url"],
                    "canonical_event_id": evaluation["canonical_event_id"],
                }
            )
            continue

        entry = grouped.setdefault(
            company_key,
            {
                "company": evaluation["company"],
                "canonical_company": company_key,
                "drives": [],
                "ctc_min_lpa": None,
                "ctc_max_lpa": None,
                "branches": set(),
                "cse_fit": False,
                "ece_fit": False,
            },
        )
        entry["drives"].append(drive)
        entry["cse_fit"] = entry["cse_fit"] or evaluation["cse_fit"]
        entry["ece_fit"] = entry["ece_fit"] or evaluation["ece_fit"]
        entry["branches"].update(evaluation["branches"])
        if evaluation["ctc_min_lpa"] is not None:
            entry["ctc_min_lpa"] = min(
                evaluation["ctc_min_lpa"],
                entry["ctc_min_lpa"] or evaluation["ctc_min_lpa"],
            )
        if evaluation["ctc_max_lpa"] is not None:
            entry["ctc_max_lpa"] = max(
                evaluation["ctc_max_lpa"],
                entry["ctc_max_lpa"] or evaluation["ctc_max_lpa"],
            )

    qualified: List[Dict[str, Any]] = []
    for entry in grouped.values():
        drives = sorted(
            entry["drives"],
            key=lambda drive: (
                drive["days_since_event"] is None,
                abs(drive["days_since_event"] or 0)
                if (drive["days_since_event"] or 0) >= 0
                else 0,
                drive["event_date"] or "",
            ),
        )
        best = drives[0]
        routes = routes_by_company.get(entry["canonical_company"], [])
        verified = verified_by_company.get(entry["canonical_company"], [])
        company_status = company_discovery_status.get(entry["company"])
        if verified:
            contact_status = "VERIFIED_RECRUITMENT_CONTACT"
        elif company_status:
            contact_status = company_status
        elif routes:
            contact_status = "UNVERIFIED_ROUTE_FOUND"
        else:
            contact_status = "NO_CONTACT_FOUND"

        qualified.append(
            {
                "company": entry["company"],
                "canonical_company": entry["canonical_company"],
                "cse_fit": entry["cse_fit"],
                "ece_fit": entry["ece_fit"],
                "ctc_min_lpa": entry["ctc_min_lpa"],
                "ctc_max_lpa": entry["ctc_max_lpa"],
                "best_ctc_lpa": entry["ctc_max_lpa"],
                "branches": sorted(entry["branches"]),
                "most_recent_drive": best,
                "drives": drives,
                "contact_status": contact_status,
                "verified_contacts": verified,
                "candidate_contact_routes": routes[:10],
                "source_colleges": sorted(
                    {drive["source_college"] for drive in drives if drive["source_college"]}
                ),
            }
        )

    qualified.sort(
        key=lambda item: (
            item["most_recent_drive"]["days_since_event"] is None,
            item["most_recent_drive"]["days_since_event"]
            if item["most_recent_drive"]["days_since_event"] is not None
            and item["most_recent_drive"]["days_since_event"] >= 0
            else 9999,
            -(item["best_ctc_lpa"] or 0),
            item["company"].lower(),
        )
    )
    return qualified, review


_CSV_FIELDS = [
    "company",
    "cse_fit",
    "ece_fit",
    "ctc_min_lpa",
    "ctc_max_lpa",
    "best_ctc_lpa",
    "branches",
    "source_colleges",
    "most_recent_drive_date",
    "days_since_drive",
    "freshness",
    "roles",
    "contact_status",
    "verified_phones",
    "candidate_contact_urls",
    "event_urls",
]


def _flatten_for_csv(company: Dict[str, Any]) -> Dict[str, Any]:
    drives = company.get("drives") or []
    return {
        "company": company.get("company"),
        "cse_fit": company.get("cse_fit"),
        "ece_fit": company.get("ece_fit"),
        "ctc_min_lpa": company.get("ctc_min_lpa"),
        "ctc_max_lpa": company.get("ctc_max_lpa"),
        "best_ctc_lpa": company.get("best_ctc_lpa"),
        "branches": "; ".join(company.get("branches") or []),
        "source_colleges": "; ".join(company.get("source_colleges") or []),
        "most_recent_drive_date": (company.get("most_recent_drive") or {}).get(
            "event_date"
        ),
        "days_since_drive": (company.get("most_recent_drive") or {}).get(
            "days_since_event"
        ),
        "freshness": (company.get("most_recent_drive") or {}).get("freshness"),
        "roles": "; ".join(
            sorted({str(drive.get("role")) for drive in drives if drive.get("role")})
        ),
        "contact_status": company.get("contact_status"),
        "verified_phones": "; ".join(
            sorted(
                {
                    str(contact.get("phone"))
                    for contact in company.get("verified_contacts") or []
                    if contact.get("phone")
                }
            )
        ),
        "candidate_contact_urls": "; ".join(
            sorted(
                {
                    str(route.get("source_url"))
                    for route in company.get("candidate_contact_routes") or []
                    if route.get("source_url")
                }
            )
        ),
        "event_urls": "; ".join(
            sorted(
                {
                    str(drive.get("event_url"))
                    for drive in drives
                    if drive.get("event_url")
                }
            )
        ),
    }


def write_outreach_artifacts(
    output_dir: Path,
    qualified: List[Dict[str, Any]],
    review: List[Dict[str, Any]],
) -> Dict[str, str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "outreach_companies.json"
    csv_path = output_dir / "outreach_companies.csv"
    review_path = output_dir / "outreach_review.json"

    json_path.write_text(
        json.dumps(qualified, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_CSV_FIELDS)
        writer.writeheader()
        for company in qualified:
            writer.writerow(_flatten_for_csv(company))
    review_path.write_text(
        json.dumps(review, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    return {
        "outreach_companies_json": str(json_path),
        "outreach_companies_csv": str(csv_path),
        "outreach_review_json": str(review_path),
    }
