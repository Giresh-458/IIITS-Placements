import re
from typing import Dict, Any

def extract_from_text(text: str, url: str) -> Dict[str, Any]:
    extracted = {
        "company_candidate": None,
        "role_candidate": None,
        "branch_candidate": None,
        "batch_candidate": None,
        "ctc_candidate": None,
        "cgpa_candidate": None,
        "event_date_candidate": None,
        "registration_deadline_candidate": None,
        "campus_mode_candidate": None,
        "event_type_candidate": None,
        "eligibility_raw": None,
        "selection_process_raw": None,
        "location_raw": None,
        "evidence": {}
    }
    
    if not text:
        return extracted
        
    # Company extraction
    company_patterns = [
        r"^\s*([A-Z][A-Za-z0-9&.,'() ]{1,60}?)\s*[–—-]\s*(?:GD Schedule\b|Group Discussion\b|Interview Schedule\b|Virtual Campus Drive\b|Campus Drive\b|Recruitment Drive\b)",
        r'(?:Company Name|Company|Company Profile|Hiring Company|Recruiting Company|Name of the Company|Company & Name)\s*(?:\||:|-)\s*([A-Z][a-zA-Z0-9\s&.,()]+?(?:LLP|Private Limited|Pvt\.? Ltd\.?|Ltd\.?|Inc\.?|Limited|Solutions|Technologies|Software|Group|Services|Enterprises|LLC|Corporation)?)(?=[\s\n\.,]+(?:for|GIET|Trident|Register|Read|Dear|on|at|with|Drive|Chennai|scheduled)|\n|\.|$|\|)',
        r'\b([A-Z][a-zA-Z0-9\s&(),\.\-]+?(?:LLP|Private Limited|Pvt\.? Ltd\.?|Ltd\.?|Inc\.?|Limited|Solutions|Technologies|Software|Group|Services|Enterprises|LLC|Corporation)?)\s*(?:\ufffd|\-|–)?\s*hiring for',
        # Company immediately after an explicit drive phrase. The lookahead
        # stops at a comma or newline so "Prime Vector, Hosur" yields
        # "Prime Vector" without swallowing the city or the next sentence.
        r'(?:Virtual\s+)?(?:Campus\s+Recruitment\s+Drive|Campus\s+Recruitment\s+Drive|Campus\s+Drive|Recruitment\s+(?:Drive|Opportunity)|Placement\s+Drive)\s*(?:by|with|of)\s*([A-Z][a-zA-Z0-9\s&().\'-]+?)(?=[,:\n]|$)',
        r'shortlist for the ([a-zA-Z0-9\s\.\&\,\-]+?) Recruitment Drive',
        # Notice headers such as "T&P-096: CAMPUS RECRUITMENT – MINTO.AI".
        r'(?:CAMPUS\s+RECRUITMENT|CAMPUS\s+DRIVE|RECRUITMENT\s+DRIVE)\s*[–—]\s*([A-Z][A-Za-z0-9&.\'() ]+?)(?=\s*(?:-|\||\n|$))',
        # Titles such as "Bondada Campus Recruitment Drive" or
        # "Besant Technologies Campus Drive". Require same-line separation so
        # a navigation label cannot be joined to the next heading.
        r'(?:^|\n)[ \t]*(?:[A-Z][^\n]{0,40}?:\s*)?([A-Z][A-Za-z0-9&.,\'() ]{2,60}?)[ \t]+(?:Campus\s+)?(?:Recruitment\s+Drive|Campus\s+Drive)\b',
        # Titles such as "Learning Routes | Campus Placement Drive 2026" and
        # "Infosys Campus Placement Drive — Batch 2026".
        r'(?:^|\n)[ \t]*([A-Z][A-Za-z0-9&.,\'() -]{2,60}?)[ \t]*[|–—-][ \t]*(?:Campus\s+)?Placement\s+Drive\b',
        r'(?:^|\n)[ \t]*([A-Z][A-Za-z0-9&.,\'() -]{2,60}?)[ \t]+Campus[ \t]+Placement[ \t]+Drive\b',
        r'(?:for the|at the)?\s*\b((?!Campus\b)[A-Z][a-zA-Z0-9\.\&\,\-]+(?:\s+[a-zA-Z0-9\.\&\,\-]+){0,4}?(?:\s+(?:Private Limited|Pvt\.? Ltd\.?|LLP|Inc\.?|Corp\.?|Services|Technologies|Technology))?)\s+(?:Campus )?Recruitment Drive',
    ]
    
    for pat in company_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            candidate = _trim_company_tail(match.group(1))
            candidate = _clean_company_candidate(candidate)
            candidate = _reconcile_company_with_body(candidate, text)
            if _is_valid_company_candidate(candidate):
                extracted["company_candidate"] = candidate
                extracted["evidence"]["company"] = {
                    "text": match.group(0),
                    "method": "structural_regex"
                }
                break
                
    # Role extraction
    role_patterns = [
        r'(?:Job Title|Job Role|Position|Role|Designation|Roles Offered|Job Profile|Profile Offered)\s*(?:\||:)\s*([A-Z][a-zA-Z0-9\s\-\u2013\u2014\ufffd&/]+(?:Engineer|Developer|Consultant|Analyst|Trainee|Manager|Executive|Specialist)?)',
        r'Positions Offered[:\-]?\s*([A-Z][a-zA-Z0-9\s\-\u2013\u2014\ufffd&/]+)',
    ]
    
    for pat in role_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            candidate = match.group(1).replace('\ufffd', '-').strip()
            if candidate.lower() not in ["profile", "name", "company", "date", "role", "branch", "details"]:
                extracted["role_candidate"] = candidate
                extracted["evidence"]["role"] = {
                    "text": match.group(0),
                    "method": "structural_regex"
                }
                break

    # Branch extraction
    branch_list, branch_raw = _extract_branch_list(text)
    if branch_list:
        extracted["branch_candidates"] = branch_list
        extracted["branch_candidate"] = branch_raw or ", ".join(branch_list)
        extracted["evidence"]["branch"] = {
            "text": branch_raw or ", ".join(branch_list),
            "method": "branches_list"
        }
    else:
        branch_patterns = [
            r'(?:Eligible Branch(?:es)?|Eligible Degree.*?Branch|Branches|B\.Tech|for B\.?tech|Academic Criteria.*?(?:Branch(?:es)?|B\.Tech|B\.E\.))[:\-\|\s]*([A-Z][a-zA-Z0-9\s,&\-/\u2013\u2014\ufffd|]+?)(?:\(|candidates|students|\n|\.|$)',
        ]
        for pat in branch_patterns:
            match = re.search(pat, text, re.IGNORECASE)
            if match:
                candidate = match.group(1).strip()
                if candidate.lower() not in ["branch", "branches"]:
                    extracted["branch_candidate"] = candidate
                    extracted["evidence"]["branch"] = {
                        "text": match.group(0),
                        "method": "structural_regex"
                    }
                    break

    # Batch extraction
    batch_patterns = [
        r'(?:Target Cohorts|batch|yop|passing out|cohorts?)\s*(?:\||:|\-|\s)\s*.*?((?:202[4-9][^\d]{0,40})*202[4-9])',
        r'((?:202[4-9]\s*(?:&|and|,)?\s*)*(?:202[4-9]))\s*\)?\s*(?:yop|passing out|batch|graduating|cohorts?)'
    ]
    for pat in batch_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            # Clean up the match to just comma separate the years
            raw_years = match.group(1)
            years = re.findall(r'(202[4-9])', raw_years)
            extracted["batch_candidate"] = " & ".join(years) + " batch"
            extracted["evidence"]["batch"] = {
                "text": match.group(0),
                "method": "structural_regex"
            }
            break
            
    # CTC extraction. A range must be preserved so qualification can use the
    # minimum guaranteed package, not the upper end.
    ctc_range_patterns = [
        r'(?:CTC|Compensation|Salary Package|Annual Package|Annual CTC|Package)\s*(?:\||:|\-)?[\s\S]{0,80}?(?:INR|Rs\.?|₹)?\s*([\d\.]+)\s*(?:LPA|Lakhs?)?\s*(?:[-–—]|to)\s*(?:INR|Rs\.?|₹)?\s*([\d\.]+)\s*(?:LPA|Lakhs?)',
        r'(?:INR|Rs\.?|₹)\s*([\d\.]+)\s*(?:LPA|Lakhs?)?\s*(?:[-–—]|to)\s*(?:INR|Rs\.?|₹)?\s*([\d\.]+)\s*(?:LPA|Lakhs?)',
    ]
    for pat in ctc_range_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            ctc_text = f"{match.group(1)}–{match.group(2)} LPA"
            extracted["ctc_candidate"] = ctc_text
            extracted["ctc_range_candidate"] = ctc_text
            extracted["evidence"]["ctc"] = {
                "text": match.group(0),
                "method": "structural_regex"
            }
            break

    ctc_patterns = [
        r'(?:CTC|Compensation|Salary Package|Annual Package|Annual CTC|CTC Valuation|Fixed CTC|Gross Salary|Package)\s*(?:\||:|\-)?\s*(?:INR|Rs\.?|₹)?\s*([\d\.]+\s*(?:LPA|Lakhs?|Per Annum))',
        r'(?:INR|Rs\.?|₹)\s*([\d\.]+\s*(?:LPA|Lakhs?|Per Annum))',
        r'([\d\.]+)\s*(?:LPA|Lakhs? Per Annum)'
    ]
    if not extracted["ctc_candidate"]:
        for pat in ctc_patterns:
            match = re.search(pat, text, re.IGNORECASE)
            if match:
                extracted["ctc_candidate"] = match.group(1).strip()
                extracted["evidence"]["ctc"] = {
                    "text": match.group(0),
                    "method": "structural_regex"
                }
                break

    # Stipend extraction
    if not extracted["ctc_candidate"]:
        stipend_match = re.search(r'(?:Stipend|Internship stipend)\s*(?:\||:|\-)?\s*(?:INR|Rs\.?|₹)?\s*([\d\.,]+\s*(?:/month|per month|pm))', text, re.IGNORECASE)
        if stipend_match:
            extracted["ctc_candidate"] = stipend_match.group(1).strip()
            extracted["evidence"]["ctc"] = {
                "text": stipend_match.group(0),
                "method": "structural_regex"
            }

    # CGPA Extraction
    cgpa_patterns = [
        r'(?:Minimum CGPA|CGPA(?: Cutoff)?|Minimum|Academic Cutoff)\s*(?:\||:|\-)?\s*([\d\.]+%?)',
        r'([\d\.]+)\s*(?:CGPA|or above)',
    ]
    for pat in cgpa_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            extracted["cgpa_candidate"] = match.group(1).strip()
            extracted["evidence"]["cgpa"] = {
                "text": match.group(0),
                "method": "structural_regex"
            }
            break

    # Dates
    reg_patterns = [
        r'(?:Register Before|Registration closes|Registration deadline)\s*(?:\||:|\-)?\s*([\d]{1,2}(?:th|st|nd|rd)?\s*[a-zA-Z]+(?:\s*[\d]{4})?|[\d]{1,2}\.[\d]{1,2}\.[\d]{2,4}|[\d]{1,2}/[\d]{1,2}/[\d]{4})',
    ]
    for pat in reg_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            extracted["registration_deadline_candidate"] = match.group(1).strip()
            extracted["evidence"]["registration_deadline"] = {
                "text": match.group(0),
                "method": "structural_regex"
            }
            break
            
    # Event Date explicit Contexts (To avoid swapping with Registration Deadline)
    ev_date_patterns = [
        r'(?:Campus Drive Date|Drive Date|Interview Date)\s*(?:\||:|\-)?\s*([\d]{1,2}(?:th|st|nd|rd)?\s*[a-zA-Z]+(?:\s*[\d]{4})?|[\d]{1,2}\.[\d]{1,2}\.[\d]{2,4}|[\d]{1,2}/[\d]{1,2}/[\d]{4})',
        r'scheduled on (?:[a-zA-Z]+, )?([\d]{1,2}\s*[a-zA-Z]+\s*[\d]{4})',
        r'Date: ([\d]{1,2}-[\d]{1,2}-[\d]{4})'
    ]
    for pat in ev_date_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            extracted["event_date_candidate"] = match.group(1).strip()
            extracted["evidence"]["event_date"] = {
                "text": match.group(0),
                "method": "structural_regex"
            }
            break

            
    # Campus mode must be supported by hiring-event context. Generic site text
    # such as "ONLINE FEE PAYMENT" must not classify an unrelated drive as virtual.
    extracted["campus_mode_candidate"] = _infer_campus_mode(text)

    return extracted


def _infer_campus_mode(text: str) -> str | None:
    """Infer mode only from explicit drive-mode phrases, not generic page words."""
    normalized = re.sub(r"\s+", " ", text or "").lower()

    if re.search(
        r"\bphysical\s+campus\s+drive\b"
        r"|\bon[- ]campus\s+(?:recruitment\s+)?drive\b"
        r"|\bmode\s+of\s+(?:the\s+)?drive\s*[:|=-]\s*physical\b",
        normalized,
    ):
        return "ON_CAMPUS"

    if re.search(
        r"\b(?:pool|pooled)\s+campus\s+(?:recruitment\s+)?drive\b"
        r"|\bmode\s+of\s+(?:the\s+)?drive\s*[:|=-]\s*(?:pool|pooled)\b",
        normalized,
    ):
        return "POOL_CAMPUS"

    if re.search(
        r"\b(?:virtual|online)\s+(?:campus\s+)?(?:recruitment\s+)?drive\b"
        r"|\bmode\s+of\s+(?:the\s+)?drive\s*[:|=-]\s*(?:virtual|online)\b"
        r"|\b(?:campus\s+)?drive\s+(?:will be|is being|was)\s+"
        r"(?:held|conducted)\s+(?:online|virtually)\b",
        normalized,
    ):
        return "VIRTUAL"

    return None


_TITLE_PREFIXES = (
    r"from\s+campus\s+to\s+career",
    r"building\s+industry\s+connections",
    r"empowering\s+future\s+careers",
    r"bridging\s+talent\s+and\s+technology",
)

_BRANCH_ALIASES = (
    (r"all\s+branches|any\s+branch", "ALL_BRANCHES"),
    (r"\bAI\s*&\s*DS\b|\bAI&DS\b|\bAIDS\b|artificial\s+intelligence(?:\s+and|\s*&)?\s*data\s+science\b", "AI_DS"),
    (r"\bAIML\b|\bAI\s*[-_&/]?\s*ML\b|artificial\s+intelligence(?:\s+and|\s*&)?\s*machine\s+learning\b", "AIML"),
    (r"\bCSE\b|computer\s+science(?:\s+and|\s*&)?\s*engineering\b|computer\s+science\b", "CSE"),
    (r"\bIT\b|information\s+technology\b", "IT"),
    (r"\bECE\b|electronics(?:\s+and|\s*&)?\s+communication\s+engineering\b", "ECE"),
    (r"\bETC\b|\bE\s*&\s*TC\b|electronics(?:\s+and|\s*&)?\s+telecommunication\b", "ETC"),
    (r"\bEIE\b|\bE\s*&\s*I\b|electronics(?:\s+and|\s*&)?\s+instrumentation\b", "EIE"),
    (r"\bEEE\b|electrical(?:\s+and|\s*&)?\s+electronics\s+engineering\b", "EEE"),
    (r"\bDATA\s+SCIENCE\b", "DATA_SCIENCE"),
    (r"\bINSTRUMENTATION\b", "INSTRUMENTATION"),
    (r"\bVLSI\b", "VLSI"),
    (r"\bML\b|machine\s+learning\b", "ML"),
    (r"\bMECH\b|mechanical\s+engineering\b", "MECH"),
    (r"civil\s+engineering\b", "CIVIL"),
    (r"cyber\s*security\b", "CYBERSECURITY"),
    (r"chemical\s+engineering\b", "CHEMICAL"),
    (r"\bMBA\b", "MBA"),
    (r"\bMCA\b", "MCA"),
    (r"\bAI\b|artificial\s+intelligence\b", "AI"),
)



_INVALID_COMPANY_NAMES = {
    "youtube",
    "facebook",
    "twitter",
    "linkedin",
    "instagram",
    "whatsapp",
    "telegram",
    "google",
    "t&p",
    "read more",
    "click here",
    "registrations",
    "registration",
    "campus",
    "recruitment",
    "drive",
    "notice",
    "profile",
    "name",
    "company",
    "date",
    "role",
    "branch",
    "details",
}


def _is_valid_company_candidate(name: str) -> bool:
    if not name or len(name) <= 2:
        return False
    lowered = name.lower().strip()
    if lowered in _INVALID_COMPANY_NAMES:
        return False
    if re.fullmatch(r"[\d\s.\-]+", name):
        return False
    if re.match(r"^(?:for|with\s+reference)\b", lowered):
        return False
    return True


def _trim_company_tail(name: str) -> str:
    """Cut sentence/connective text that follows a company name."""
    value = re.sub(r"\s+", " ", name or "").strip()
    value = re.split(
        r"(?<=[.!?])\s+(?=(?:Role|Job|Drive|Date|Interview|CTC|Batch|Branches|"
        r"Eligibility|Location|Company|Registration|Salary|Package|Minimum|"
        r"Selection)\b)",
        value,
        maxsplit=1,
    )[0]
    value = re.split(r"\s+(?:on|for|at|is|will|has|with|in)\b", value, maxsplit=1)[0]
    return value


def _is_negative_sidebar_class(label: str) -> bool:
    """Layout classes such as `sidebar-none` mean no sidebar, not a sidebar."""
    return any(
        flag in label
        for flag in ("sidebar-none", "no-sidebar", "sidebar-off", "sidebar-divider-off")
    )


def _clean_company_candidate(name: str) -> str:
    """Remove page-title decoration that is not part of the company name."""
    if not name:
        return ""

    value = re.sub(r"\s+", " ", name).strip(" \t\r\n-–—:;,|")
    for prefix in _TITLE_PREFIXES:
        value = re.sub(rf"^{prefix}\s*:\s*", "", value, flags=re.IGNORECASE)
    value = re.sub(
        r"^(?:with\s+reference\s+to\s+the|for\s+the)\s+", "", value, flags=re.IGNORECASE
    )
    value = re.sub(r"\s+(?:Campus|Recruitment)\s+Drive\b.*$", "", value, flags=re.IGNORECASE)
    value = re.sub(
        r"\s+(?:GET|PPO|Internship)\s+Recruitment\b.*$", "", value, flags=re.IGNORECASE
    )
    value = re.sub(
        r"\s+for\s+(?:MBA|MCA|B\.?Tech|Diploma|B\.?E\.?)\b.*$", "", value, flags=re.IGNORECASE
    )
    value = re.sub(
        r"\s*[-–—|]?\s*(?:Registrations?|Register)\b.*$", "", value, flags=re.IGNORECASE
    )
    value = re.sub(r"^(?:Campus|Recruitment)\s+", "", value, flags=re.IGNORECASE)
    value = value.strip(" \t\r\n-–—:;,|")

    if value.endswith(".") and not re.search(
        r"\b(?:Pvt|Ltd|Inc|Co|Corp|LLP|Limited)\.$", value, re.IGNORECASE
    ):
        value = value[:-1].rstrip()
    return value


def _reconcile_company_with_body(name: str, text: str) -> str:
    """Drop a trailing drive-mode adjective only when the page names the shorter company."""
    for suffix in ("Virtual", "Physical", "Online", "Pooled", "Pool"):
        base = re.sub(rf"\s+{suffix}$", "", name, flags=re.IGNORECASE)
        if base != name and re.search(rf"\bby\s+{re.escape(base)}\b", text, re.IGNORECASE):
            return base
    return name


def _extract_branch_list(text: str) -> tuple[list[str], str | None]:
    """Extract named engineering branches from narrative or labelled lists."""
    segments = []
    raw_label = None

    narrative = re.search(
        r"(?:for\s+)?(?:final[- ]year\s+)?students\s+(?:of|from)\s+the\s+"
        r"([\s\S]{0,600}?)\s+departments?\b",
        text,
        re.IGNORECASE,
    )
    if narrative:
        segments.append(narrative.group(1))

    all_branches = re.search(
        r"\b(?:all|any)\s+branches?\b[^\n]{0,160}", text, re.IGNORECASE
    )
    if all_branches:
        segments.append(all_branches.group(0))
        raw_label = raw_label or all_branches.group(0).strip()

    labelled = re.search(
        r"(?:Eligible\s+Branch(?:es)?|Branches?|Eligible\s+Courses?|Eligible\s+Qualification|Eligible\s+Degree)\s*[:\-]\s*"
        r"([\s\S]{0,600}?)"
        r"(?=\n\s*(?:Minimum|CGPA|Eligible\s+Batch|Job\s+Location|Location|Academic|"
        r"Selection|Required|Salary|CTC|Stipend|Internship|Full[- ]Time|Duration|"
        r"Registration|Important)\b|\n\s*\n|$)",
        text,
        re.IGNORECASE,
    )
    if labelled:
        segments.append(labelled.group(1))
        raw_label = labelled.group(1).strip()

    found: list[str] = []
    for segment in segments:
        for pattern, code in _BRANCH_ALIASES:
            if code not in found and re.search(pattern, segment, re.IGNORECASE):
                found.append(code)

    if "AI_DS" in found:
        found = [code for code in found if code not in {"AI", "DATA_SCIENCE"}]
    if "AIML" in found:
        found = [code for code in found if code not in {"AI", "ML"}]

    raw = raw_label or (narrative.group(1).strip() if narrative else None)
    return found, raw


def _company_from_notice_header(header: str) -> str | None:
    """Extract a company from an accordion notice title such as 'T&P-096: ...'."""
    if not header:
        return None

    text = re.sub(
        r"^\s*\d{1,2}\s*,\s*[A-Za-z]{3,}\s*\d{4}\s*:\s*", "", header, flags=re.IGNORECASE
    )
    text = re.sub(r"^\s*T&P\s*[-–—]?\s*\d+\s*:\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^\s*\d{2,4}\s*:\s*", "", text)

    patterns = (
        r"(.+?)\s+Campus\s+Recruitment\s+Drive\b",
        r"(.+?)\s*[–—]\s*Recruitment\s+Drive\b",
        r"(.+?)\s+Recruitment\s*[–—]\s*",
        r"(.+?)\s+Recruitment\s+Drive\b",
        r"(.+?)\s*[–—]\s*(?:Online\s+Assessment|Assessment|Interview|Schedule|Eligibility|Registration|Test)\b",
        r"[–—|]\s*([A-Z][A-Za-z0-9&.'-]{1,40})\s+RECRUITMENT\b",
        r"(?:CAMPUS\s+RECRUITMENT|CAMPUS\s+DRIVE|RECRUITMENT\s+DRIVE)\s*[–—]\s*(.+)",
        r"(?:Campus\s+Recruitment(?:\s+Drive|\s+Opportunity)?|Recruitment\s+Drive)\s+(?:by|with|of)\s+(.+)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        candidate = match.group(1)
        candidate = re.split(r"\s+[-–—]\s+|\s+\|\s+", candidate)[0]
        candidate = re.sub(
            r"\s*[-–—]?\s*Registrations?\b.*$", "", candidate, flags=re.IGNORECASE
        )
        candidate = _clean_company_candidate(candidate)
        if candidate.lower() in {
            "campus",
            "recruitment",
            "campus recruitment",
            "recruitment drive",
            "campus drive",
        }:
            continue
        if _is_valid_company_candidate(candidate) and len(candidate) <= 80:
            return candidate
    return None


def _extract_accordion_candidates(html: str, url: str, metadata: dict) -> list:
    """Extract one candidate per inline accordion notice (feed pages such as RGUKT)."""
    if not html:
        return []

    from bs4 import BeautifulSoup

    from src.extraction.date_normalizer import extract_dates
    from src.models.domain import HiringEventCandidate

    soup = BeautifulSoup(html, "html.parser")
    pairs = []
    seen_targets = set()

    for control in soup.find_all("a", attrs={"data-toggle": True}):
        href = control.get("href") or ""
        if not href.startswith("#"):
            continue
        target_id = href[1:]
        if not target_id or target_id in seen_targets:
            continue
        target = soup.find(id=target_id)
        if target is None:
            continue
        header = control.get_text(" ", strip=True)
        body = target.get_text("\n", strip=True)
        if not header or not body:
            continue
        seen_targets.add(target_id)
        pairs.append((header, body, target_id))

    if len(pairs) < 2:
        return []

    hiring = re.compile(
        r"recruit|hiring|internship|campus\s+drive|placement\s+drive|\bppo\b",
        re.IGNORECASE,
    )
    candidates = []
    for header, body, target_id in pairs:
        combined = f"{header}\n{body}"
        if not hiring.search(combined):
            continue

        extracted = extract_from_text(combined, url)
        company = _company_from_notice_header(header) or extracted.get("company_candidate")
        company = _clean_company_candidate(company or "")
        if not _is_valid_company_candidate(company):
            continue

        branches = extracted.get("branch_candidates")
        if not branches:
            branches, _ = _extract_branch_list(combined)
        candidate = HiringEventCandidate(
            event_url=f"{url}#{target_id}",
            source_seed_url=metadata.get("seed_url") or "",
            institution=metadata.get("institution") or "UNKNOWN",
            event_title=header[:300],
            company_name=company,
            role=extracted.get("role_candidate"),
            ctc_raw=extracted.get("ctc_candidate"),
            batch=extracted.get("batch_candidate"),
            eligible_branches=list(branches),
            campus_mode=extracted.get("campus_mode_candidate"),
            evidence=dict(extracted.get("evidence") or {}),
            raw_text_excerpt=combined[:1000],
        )
        candidate.evidence["company"] = {"text": header, "method": "notice_header"}
        if branches:
            candidate.evidence["branch"] = {
                "text": ", ".join(branches),
                "method": "branches_list",
            }

        event_date, event_raw, event_conf, reg_date, reg_raw, _ = extract_dates(
            combined, combined
        )
        candidate.event_date = event_date
        candidate.event_date_raw = event_raw
        candidate.event_date_confidence = event_conf
        candidate.registration_deadline = reg_date
        candidate.registration_deadline_raw = reg_raw
        candidates.append(candidate)

    return candidates


def get_page_type(url: str, text: str) -> str:
    """Legacy helper for crawler."""
    t = text.lower()
    if 'event' in url.lower() or 'notice' in url.lower() or 'drive' in url.lower() or 'test.com' in url.lower():
        if any(w in t for w in ['b.tech', 'mca', 'eligible', 'ctc', 'lpa', 'campus drive', 'recruitment']):
            return 'EVENT_DETAIL'
    return 'OTHER'

def _looks_like_event_listing(scope) -> bool:
    """Identify archive/index pages whose text combines multiple unrelated notices."""
    heading_terms = re.compile(
        r"\b(recruitment|hiring|placement|campus\s+drive|drive)\b",
        re.IGNORECASE,
    )
    metadata_heading = re.compile(
        r"^(location|host|start\s+date|end\s+date|time|date|venue)\b",
        re.IGNORECASE,
    )

    event_headings = set()
    for heading in scope.find_all(["h2", "h3", "h4", "h5"]):
        text = re.sub(r"\s+", " ", heading.get_text(" ", strip=True)).strip()
        if not text or metadata_heading.match(text):
            continue
        if heading_terms.search(text):
            event_headings.add(text.lower())

    event_links = set()
    for link in scope.find_all("a", href=True):
        label = link.get_text(" ", strip=True)
        searchable = f"{label} {link.get('href', '')}"
        if heading_terms.search(searchable) or re.search(
            r"\b(campus|placement|notice)\b", searchable, re.IGNORECASE
        ):
            event_links.add((link.get("href", ""), label.lower()))

    # A detail page often repeats its own title in an H1 and an H2. Deduplicate
    # first so that repetition is not mistaken for a multi-notice archive.
    # Section headings such as "Placement Drive Details" are not notices, so a
    # listing also needs multiple event links.
    if len(event_headings) >= 2 and len(event_links) >= 2:
        return True

    # Only treat a heading-less page as a listing when it carries many
    # distinct event links (for example, a notice-board index).
    return len(event_headings) == 0 and len(event_links) >= 5


def _extract_candidate_text(html: str, fallback_text: str, url: str) -> str | None:
    """Return one page's primary content without site chrome or related posts."""
    if not html:
        return fallback_text

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")

    # Scope a detail page to its title's article BEFORE removing site-wide
    # chrome. Some themes wrap post content in containers whose classes look
    # like related/recent-post areas; deleting those from the document first
    # can accidentally detach the primary article or its body.
    heading = soup.find("h1", class_="entry-title")
    if heading is None:
        first_h1 = soup.find("h1")
        if first_h1 is not None and first_h1.find_parent("article") is not None:
            heading = first_h1

    primary_article = heading.find_parent("article") if heading else None
    if primary_article is not None:
        title_text = heading.get_text(" ", strip=True)
        isolated_soup = BeautifulSoup(str(primary_article), "html.parser")
        scope = isolated_soup.find("article") or isolated_soup

        for element in list(
            scope.find_all(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"])
        ):
            if element.parent is not None and getattr(element, "attrs", None) is not None:
                element.decompose()

        chrome_tokens = (
            "related-post", "related_posts", "sidebar", "post-navigation",
            "comments-area", "comment-respond", "site-footer", "footer-widget",
            "widget-area", "recent-posts", "recent-notices", "breadcrumb",
            "nav-menu", "social-share", "author-box", "post-meta",
        )
        for element in list(scope.find_all(True)):
            if element.parent is None or getattr(element, "attrs", None) is None:
                continue
            classes = element.get("class", [])
            if isinstance(classes, str):
                classes = [classes]
            identifier = str(element.get("id", ""))
            label = " ".join([identifier, *[str(item) for item in classes]]).lower()
            if _is_negative_sidebar_class(label):
                continue
            if any(token in label for token in chrome_tokens):
                element.decompose()

        # Body selectors are evaluated only inside the primary article, so
        # sibling related-post cards cannot create selector ambiguity.
        body_selectors = (
            "[itemprop='articleBody']",
            ".entry-content",
            ".post-content",
            ".article-content",
            ".td-post-content",
            ".single-post-content",
        )
        body_scope = scope
        for selector in body_selectors:
            matches = scope.select(selector)
            if len(matches) == 1:
                body_scope = matches[0]
                break

        for table in list(body_scope.find_all("table")):
            headers = [th.get_text(" ", strip=True) for th in table.find_all("th")]
            for row in table.find_all("tr"):
                cells = [td.get_text(" ", strip=True) for td in row.find_all("td")]
                if not cells:
                    continue
                row_text = []
                for index, cell in enumerate(cells):
                    if index < len(headers) and headers[index]:
                        row_text.append(f"{headers[index]}: {cell}")
                    else:
                        row_text.append(cell)
                new_div = isolated_soup.new_tag("div")
                new_div.string = " | ".join(row_text)
                table.insert_before(new_div)
            table.decompose()

        body_text = body_scope.get_text(separator="\n", strip=True)
        if title_text and title_text.lower() not in body_text.lower():
            return f"{title_text}\n{body_text}".strip()
        return body_text

    # No article-scoped H1: handle archive pages and themes without <article>.
    # Strip semantic chrome first, including the <header> used for institutional
    # navigation on pages such as AAA College's placement detail page.
    for element in list(
        soup.find_all(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"])
    ):
        if element.parent is not None and getattr(element, "attrs", None) is not None:
            element.decompose()

    chrome_tokens = (
        "related-post", "related_posts", "sidebar", "post-navigation",
        "comments-area", "comment-respond", "site-footer", "footer-widget",
        "widget-area", "recent-posts", "recent-notices", "breadcrumb",
        "nav-menu", "social-share", "author-box", "site-header", "masthead",
        "site-navigation", "main-navigation", "primary-navigation",
        "header-widget", "header-top", "top-bar", "skip-link",
    )
    for element in list(soup.find_all(True)):
        if element.parent is None or getattr(element, "attrs", None) is None:
            continue
        classes = element.get("class", [])
        if isinstance(classes, str):
            classes = [classes]
        identifier = str(element.get("id", ""))
        label = " ".join([identifier, *[str(item) for item in classes]]).lower()
        if _is_negative_sidebar_class(label):
            continue
        if any(token in label for token in chrome_tokens):
            element.decompose()

    body_selectors = (
        "[itemprop='articleBody']",
        ".entry-content",
        ".post-content",
        ".article-content",
        ".td-post-content",
        ".single-post-content",
    )
    scope = None
    for selector in body_selectors:
        matches = soup.select(selector)
        if matches:
            if len(matches) != 1:
                return None
            scope = matches[0]
            break

    if scope is None:
        articles = soup.find_all("article")
        if len(articles) == 1:
            scope = articles[0]
        elif len(articles) > 1:
            return None
        else:
            main_regions = soup.find_all("main")
            if len(main_regions) == 1:
                scope = main_regions[0]
            elif len(main_regions) > 1:
                return None
            else:
                scope = soup.body or soup

    if _looks_like_event_listing(scope):
        return None

    for table in list(scope.find_all("table")):
        headers = [th.get_text(" ", strip=True) for th in table.find_all("th")]
        for row in table.find_all("tr"):
            cells = [td.get_text(" ", strip=True) for td in row.find_all("td")]
            if not cells:
                continue
            row_text = []
            for index, cell in enumerate(cells):
                if index < len(headers) and headers[index]:
                    row_text.append(f"{headers[index]}: {cell}")
                else:
                    row_text.append(cell)
            new_div = soup.new_tag("div")
            new_div.string = " | ".join(row_text)
            table.insert_before(new_div)
        table.decompose()

    return scope.get_text(separator="\n", strip=True)

def extract_event_candidate(html: str, text: str, url: str, metadata: dict = None) -> Any:
    """Extract one event candidate only from the page's primary article content."""
    from src.models.domain import HiringEventCandidate

    scoped_text = _extract_candidate_text(html, text, url)
    if scoped_text is None:
        return None
    text = scoped_text

    # Do not promote generic navigation or non-hiring notices to event records.
    if get_page_type(url, text) != "EVENT_DETAIL":
        return None

    extracted = extract_from_text(text, url)
    if not extracted.get("company_candidate"):
        return None

    branches = extracted.get("branch_candidates")
    if branches is None:
        branches = (
            [b.strip() for b in extracted.get("branch_candidate", "").split(",")]
            if extracted.get("branch_candidate")
            else []
        )

    return HiringEventCandidate(
        event_url=url,
        source_seed_url=metadata.get('seed_url') if metadata and metadata.get('seed_url') else "",
        institution=metadata.get('institution') if metadata else "UNKNOWN",
        event_title="Campus Drive",
        company_name=extracted["company_candidate"],
        role=extracted.get("role_candidate"),
        ctc_raw=extracted.get("ctc_candidate"),
        batch=extracted.get("batch_candidate"),
        eligible_branches=branches,
        campus_mode=extracted.get("campus_mode_candidate"),
        evidence=extracted.get("evidence", {}),
        raw_text_excerpt=text[:1000]
    )


def _extract_rgukt_notice_candidates(html: str, url: str, metadata: dict) -> list:
    """Parse RGUKT's mixed notice board for its inline T&P recruitment notices."""
    from datetime import datetime

    from bs4 import BeautifulSoup

    from src.models.domain import HiringEventCandidate
    from src.normalization.branch_normalizer import normalize_branch
    from src.normalization.compensation_normalizer import normalize_compensation
    from src.normalization.date_normalizer import parse_date_to_iso

    if "hub.rgukt.ac.in" not in url or "/hub/notice/index" not in url:
        return []

    soup = BeautifulSoup(html, "html.parser")
    candidates = []
    for index, item in enumerate(soup.select("div.notice-item")):
        heading = item.find(["h1", "h2"])
        title = " ".join(heading.get_text(" ", strip=True).split()) if heading else ""
        body = item.select_one(".notice-body") or item
        text = " ".join(body.get_text(" ", strip=True).split())
        haystack = f"{title} {text}"
        if not re.search(
            r"campus recruitment|recruitment notification|recruitment drive|"
            r"recruitment opportunity|placement",
            haystack,
            re.IGNORECASE,
        ):
            continue
        if re.search(
            r"innovation challenge|hackathon|quiz|competition", haystack, re.IGNORECASE
        ):
            continue

        company_match = re.search(
            r"\bCompany\s*:\s*(.+?)"
            r"(?=\s+(?:Website|Position|Job Role|Job Location|Eligible|"
            r"CTC|Stipend|Bond|Number|Training|Minimum|Qualifications?|"
            r"Selection|Responsibilities|Last Date|Registration|$))",
            text,
            re.IGNORECASE,
        )
        company = company_match.group(1).strip(" ,.;|-") if company_match else ""
        if not company:
            clean_title = re.sub(
                r"^\s*\d{1,2}\s+\w{3,9}\s+20\d{2}[,\s]*\d{0,2}:?\d{0,2}\s*(?:AM|PM)?\s*NEW\s*",
                "",
                title,
                flags=re.IGNORECASE,
            )
            clean_title = re.sub(r"^\s*T&P\s*[-/]?\s*\d+\s*:\s*", "", clean_title, flags=re.IGNORECASE)
            by_match = re.search(r"\bby\s+(.+?)(?:\s*[-–—]|$)", clean_title, re.IGNORECASE)
            at_match = re.search(r"\bat\s+(.+?)(?:\s*[-–—]|$)", clean_title, re.IGNORECASE)
            dash_match = re.search(
                r"(?:Drive|Notification|Opportunity|Recruitment)\s*[–—]\s*(.+?)(?:\s*\||$)",
                clean_title,
                re.IGNORECASE,
            )
            if by_match:
                company = by_match.group(1)
            elif at_match:
                company = at_match.group(1)
            elif dash_match:
                company = dash_match.group(1)
            company = re.sub(
                r"\s*[-–—]?\s*(?:Registrations?|Registration|Reg\.).*$",
                "",
                company or "",
                flags=re.IGNORECASE,
            ).strip(" ,.;|-")
        if not company:
            continue

        role_match = re.search(
            r"\b(?:Job Role|Position|Designation)\s*:\s*(.+?)"
            r"(?=\s+(?:Job Location|Eligible|CTC|Stipend|Bond|Number|"
            r"Training|Minimum|Qualifications?|Selection|Responsibilities|"
            r"Last Date|Registration|$))",
            text,
            re.IGNORECASE,
        )
        role = role_match.group(1).strip(" ,.;|-") if role_match else ""
        branches_match = re.search(
            r"\b(?:Eligible\s+Branches?|Branches?)\s*[:\-]?\s*(.+?)"
            r"(?=\s+(?:Minimum|CGPA|CTC|Stipend|Bond|Number|Training|"
            r"Qualifications?|Selection|Responsibilities|Last Date|$))",
            text,
            re.IGNORECASE,
        )
        branches_raw = branches_match.group(1).strip(" ,.;|-") if branches_match else ""
        ctc_match = re.search(
            r"(?:CTC|package)[^₹\d]{0,80}"
            r"(₹?\s*[\d.]+\s*(?:[-–—]\s*[\d.]+)?\s*LPA)",
            text,
            re.IGNORECASE,
        )
        ctc_raw = ctc_match.group(1).strip() if ctc_match else ""
        ctc_amount = None
        if ctc_raw:
            amount, _, unit, _, _ = normalize_compensation(ctc_raw, text)
            if unit == "LPA" and amount is not None:
                ctc_amount = float(amount)

        branches = []
        for chunk in re.split(r"[,;/]|\band\b|&", branches_raw or ""):
            for code in normalize_branch([chunk]):
                if code not in branches:
                    branches.append(code)

        date_match = re.search(r"(\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2})", title)
        event_date_raw = date_match.group(1) if date_match else ""
        event_date_iso = parse_date_to_iso(event_date_raw, title) if event_date_raw else None
        deadline_match = re.search(
            r"(?:Last Date(?: to Apply| to Register)?|Registration Deadline)\s*[:\-]?\s*"
            r"(\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})",
            text,
            re.IGNORECASE,
        )
        deadline_raw = deadline_match.group(1) if deadline_match else ""
        deadline_iso = parse_date_to_iso(deadline_raw, text) if deadline_raw else None

        event_url = f"{url}#{item.get('id') or f'notice-{index}'}"
        candidates.append(
            HiringEventCandidate(
                institution=metadata.get("institution") or "RGUKT Basar",
                company_name=company,
                event_title=title,
                event_url=event_url,
                source_seed_url=metadata.get("seed_url") or url,
                role=role or None,
                eligible_branches=branches,
                ctc=ctc_amount,
                ctc_raw=ctc_raw or None,
                event_date=(
                    datetime.strptime(event_date_iso, "%Y-%m-%d")
                    if event_date_iso
                    else None
                ),
                event_date_raw=event_date_raw or None,
                registration_deadline=(
                    datetime.strptime(deadline_iso, "%Y-%m-%d")
                    if deadline_iso
                    else None
                ),
                registration_deadline_raw=deadline_raw or None,
                campus_mode="ON_CAMPUS",
                event_status="ACTIVE_OPPORTUNITY",
                raw_text_excerpt=text[:1200],
                evidence={
                    "company": {
                        "text": f"Company: {company}",
                        "method": "rgukt_notice_body",
                        "confidence": "HIGH",
                    },
                    "role": {
                        "text": role,
                        "method": "rgukt_notice_body",
                        "confidence": "HIGH" if role else "UNKNOWN",
                    },
                    "branch": {
                        "text": branches_raw or "No branch list stated",
                        "method": "rgukt_notice_body",
                        "confidence": "HIGH" if branches else "UNKNOWN",
                    },
                    "ctc": {
                        "text": ctc_raw,
                        "method": "rgukt_notice_body",
                        "confidence": "HIGH" if ctc_amount is not None else "UNKNOWN",
                    },
                    "event_date": {
                        "text": event_date_raw,
                        "method": "rgukt_notice_heading",
                        "confidence": "HIGH" if event_date_iso else "UNKNOWN",
                    },
                },
            )
        )
    return candidates


def extract_candidates_from_pages(pages):
    """Extract hiring-event candidates from raw page captures produced by Crawling."""
    from datetime import datetime, timedelta
    from src.extraction.date_normalizer import extract_dates, is_event_recent

    candidates = []
    for index, page in enumerate(pages):
        if not isinstance(page, dict):
            raise ValueError(f"Crawled page record {index} must be an object.")

        url = page.get("url")
        html = page.get("html", "")
        text = page.get("text", "")
        institution = page.get("institution")
        seed_url = page.get("seed_url", "")

        if not isinstance(url, str) or not url.strip():
            raise ValueError(f"Crawled page record {index} requires a URL.")
        if not isinstance(html, str) or not isinstance(text, str):
            raise ValueError(
                f"Crawled page record {index} HTML and text must be strings."
            )
        if not isinstance(institution, str) or not institution.strip():
            raise ValueError(
                f"Crawled page record {index} requires an institution."
            )

        metadata = {"institution": institution, "seed_url": seed_url}

        notice_candidates = _extract_rgukt_notice_candidates(html, url, metadata)
        if notice_candidates:
            candidates.extend(notice_candidates)
            continue

        # Inline feed pages (for example, Bootstrap accordions) carry several
        # notices in one document. Parse each notice block separately before
        # falling back to single-article extraction.
        feed_candidates = _extract_accordion_candidates(html, url, metadata)
        if feed_candidates:
            candidates.extend(feed_candidates)
            continue

        scoped_text = _extract_candidate_text(html, text, url)
        if scoped_text is None:
            continue

        candidate = extract_event_candidate(
            "",
            scoped_text,
            url,
            metadata,
        )
        if not candidate:
            continue

        # Date parsing must use the same article-scoped content as company/role
        # parsing; otherwise a sidebar or related post can supply another event's date.
        event_date, event_raw, event_conf, reg_date, reg_raw, reg_conf = extract_dates(
            scoped_text, scoped_text
        )
        candidate.event_date = event_date
        candidate.event_date_raw = event_raw
        candidate.event_date_confidence = event_conf
        candidate.registration_deadline = reg_date
        candidate.registration_deadline_raw = reg_raw

        if event_date:
            now = datetime.now()
            candidate.is_recent = is_event_recent(
                event_date, now - timedelta(days=15), now
            )
            if candidate.is_recent:
                candidate.event_status = "COMPLETED_15D"

        candidates.append(candidate)

    return candidates
