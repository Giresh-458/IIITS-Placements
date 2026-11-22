"""Branch umbrella rules shared by qualification and classification.

CSE is the computing umbrella (CSE, IT, AI&DS, AIML, cybersecurity, data
science). ECE is the electronics umbrella (ECE, EEE, EIE, E&TC,
instrumentation, VLSI). ALL_BRANCHES satisfies both.
"""

import re
from typing import Iterable, Tuple

CSE_BRANCH_CODES = frozenset(
    {
        "AI",
        "AI_DS",
        "AIDS",
        "AIML",
        "AI_ML",
        "COMPUTER_ENGINEERING",
        "COMPUTER_SCIENCE",
        "CS",
        "CSE",
        "CSE_AI_ML",
        "CSE_CYBER_SECURITY",
        "CSE_DS",
        "CYBERSECURITY",
        "CYBER_SECURITY",
        "DATA_SCIENCE",
        "INFORMATION_TECHNOLOGY",
        "IT",
        "MACHINE_LEARNING",
        "ML",
    }
)

ECE_BRANCH_CODES = frozenset(
    {
        "E_AND_I",
        "E_AND_TC",
        "ECE",
        "EEE",
        "EIE",
        "ELECTRICAL",
        "ELECTRICAL_AND_ELECTRONICS",
        "ELECTRONICS",
        "ELECTRONICS_AND_COMMUNICATION",
        "ELECTRONICS_AND_INSTRUMENTATION",
        "ELECTRONICS_AND_TELECOMMUNICATION",
        "EMBEDDED",
        "ETC",
        "INSTRUMENTATION",
        "TELECOMMUNICATION",
        "VLSI",
    }
)

_ALIASES = {
    "AIDS": "AI_DS",
    "AI_AND_DS": "AI_DS",
    "AI_DATA_SCIENCE": "AI_DS",
    "AI_AND_ML": "AIML",
    "ARTIFICIAL_INTELLIGENCE": "AI",
    "ARTIFICIAL_INTELLIGENCE_AND_DATA_SCIENCE": "AI_DS",
    "ARTIFICIAL_INTELLIGENCE_AND_MACHINE_LEARNING": "AIML",
    "COMPUTER_SCIENCE_AND_ENGINEERING": "CSE",
    "COMPUTER_SCIENCE_ENGINEERING": "CSE",
    "CYBER": "CYBERSECURITY",
    "DATA_ENGINEERING": "DATA_SCIENCE",
    "EANDTC": "ETC",
    "E_AND_I": "EIE",
    "E_AND_TC": "ETC",
    "E_I": "EIE",
    "E_TC": "ETC",
    "ELECTRICAL_AND_ELECTRONICS": "EEE",
    "ELECTRICAL_AND_ELECTRONICS_ENGINEERING": "EEE",
    "ELECTRICAL_ELECTRONICS": "EEE",
    "ELECTRONICS_AND_COMMUNICATION": "ECE",
    "ELECTRONICS_AND_COMMUNICATION_ENGINEERING": "ECE",
    "ELECTRONICS_AND_INSTRUMENTATION": "EIE",
    "ELECTRONICS_AND_INSTRUMENTATION_ENGINEERING": "EIE",
    "ELECTRONICS_AND_TELECOMMUNICATION": "ETC",
    "ELECTRONICS_AND_TELECOMMUNICATION_ENGINEERING": "ETC",
    "ELECTRONICS_TELECOMMUNICATION": "ETC",
    "ELECTRONICS_COMMUNICATION": "ECE",
    "ELECTRONICS_INSTRUMENTATION": "EIE",
    "EMBEDDED_SYSTEMS": "EMBEDDED",
    "INFORMATION_TECHNOLOGY_ENABLED": "IT",
    "INSTRUMENTATION_ENGINEERING": "INSTRUMENTATION",
    "MACHINE_LEARNING": "ML",
    "TELECOMMUNICATION_ENGINEERING": "ETC",
    "VLSI_DESIGN": "VLSI",
}


def normalize_branch_code(value: str) -> str:
    code = re.sub(r"[^A-Z0-9]+", "_", str(value or "").upper()).strip("_")
    return _ALIASES.get(code, code)


def branch_fit(branches: Iterable[str]) -> Tuple[bool, bool]:
    """Return (CSE fit, ECE fit) for a list of canonical branch codes."""
    codes = {normalize_branch_code(branch) for branch in branches if branch}
    if "ALL_BRANCHES" in codes:
        return True, True
    return bool(codes & CSE_BRANCH_CODES), bool(codes & ECE_BRANCH_CODES)
