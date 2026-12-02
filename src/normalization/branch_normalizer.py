import re
from typing import List

_BRANCH_PATTERNS = (
    (r"all\s+branches|any\s+branch", "ALL_BRANCHES"),
    (r"\bai\s*[-_&]?\s*ds\b|\baids\b|artificial\s+intelligence\s*(?:and|&)?\s*data\s+science", "AI_DS"),
    (r"\baiml\b|\bai\s*[-_&/]?\s*ml\b|artificial\s+intelligence\s*(?:and|&)?\s*machine\s+learning", "AIML"),
    (r"\bcse\b|\bcs\b|computer\s+science", "CSE"),
    (r"\bit\b|information\s+technology", "IT"),
    (r"\bece\b|electronics\s*(?:and|&)?\s*communication\s+engineering", "ECE"),
    (r"\betc\b|e\s*&\s*tc|electronics\s*(?:and|&)?\s*telecommunication", "ETC"),
    (r"\beie\b|\be\s*&\s*i\b|electronics\s*(?:and|&)?\s*instrumentation", "EIE"),
    (r"\beee\b|electrical\s*(?:and|&)?\s*electronics\s+engineering|\belectrical\s+engineering\b", "EEE"),
    (r"\belectronics\b", "ELECTRONICS"),
    (r"data\s+science", "DATA_SCIENCE"),
    (r"instrumentation", "INSTRUMENTATION"),
    (r"\bvls[a-z]*\b", "VLSI"),
    (r"\bml\b|machine\s+learning", "ML"),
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
    "ai",
    "ai_ds",
    "aiml",
    "cse",
    "it",
    "ece",
    "etc",
    "eie",
    "eee",
    "electronics",
    "data_science",
    "instrumentation",
    "vlsi",
    "ml",
    "mech",
    "civil",
    "chemical",
    "cybersecurity",
    "mba",
    "mca",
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
            if code == "AI" and re.search(
                r"data\s+science|ai\s*[-_&/]?\s*ds|\baids\b|"
                r"ai\s*[-_&/]?\s*ml|\baiml\b|machine\s+learning",
                value,
            ):
                continue
            if code == "AI_DS" and "AI_DS" in normalized:
                continue
            if code == "DATA_SCIENCE" and "AI_DS" in normalized:
                continue
            if code == "ML" and "AIML" in normalized:
                continue
            if re.search(pattern, value):
                normalized.add(code)

    if "AI_DS" in normalized:
        normalized.discard("AI")
        normalized.discard("DATA_SCIENCE")
    if "AIML" in normalized:
        normalized.discard("AI")
        normalized.discard("ML")

    return sorted(normalized)
