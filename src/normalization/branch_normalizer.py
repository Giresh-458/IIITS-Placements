import re
from typing import List

_BRANCH_PATTERNS = (
    (r"all\s+branches|any\s+branch", "ALL_BRANCHES"),
    (r"\bai\s*[-_&]?\s*ds\b|\baids\b|artificial\s+intelligence\s*(?:and|&)?\s*data\s+science", "AI_DS"),
    (r"\bcse\b|\bcs\b|computer\s+science", "CSE"),
    (r"\bit\b|information\s+technology", "IT"),
    (r"\bece\b|electronics\s*(?:and|&)?\s*communication\s+engineering", "ECE"),
    (r"\beee\b|electrical\s*(?:and|&)?\s*electronics\s+engineering", "EEE"),
    (r"\bmech\b|mechanical\s+engineering", "MECH"),
    (r"\bcivil\b|civil\s+engineering", "CIVIL"),
    (r"\bchemical\b|chemical\s+engineering", "CHEMICAL"),
    (r"cyber\s*security|cybersecurity", "CYBERSECURITY"),
    (r"\bmba\b", "MBA"),
    (r"\bmca\b", "MCA"),
    (r"\bai\b|artificial\s+intelligence", "AI"),
)

_CANONICAL_CODES = {
    "all_branches",
    "ai_ds",
    "cse",
    "it",
    "ece",
    "eee",
    "mech",
    "civil",
    "chemical",
    "cybersecurity",
    "mba",
    "mca",
    "ai",
}


def normalize_branch(branches: List[str]) -> List[str]:
    normalized = set()

    for branch in branches:
        value = (branch or "").lower().strip()
        if not value:
            continue

        if value in _CANONICAL_CODES:
            normalized.add(value.upper())
            continue

        if re.search(r"all\s+branches|any\s+branch", value):
            normalized.add("ALL_BRANCHES")
            continue

        for pattern, code in _BRANCH_PATTERNS:
            if code == "ALL_BRANCHES":
                continue
            if code == "AI" and re.search(r"data\s+science|ai\s*[-_&]?\s*ds|\baids\b", value):
                continue
            if code == "AI_DS" and "AI_DS" in normalized:
                continue
            if re.search(pattern, value):
                normalized.add(code)

    return sorted(normalized)
