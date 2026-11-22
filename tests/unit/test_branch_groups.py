import pytest

from src.classification.branch_groups import branch_fit


@pytest.mark.parametrize(
    "branch",
    ["CSE", "IT", "AI_DS", "AIML", "AI_ML", "CYBERSECURITY", "DATA_SCIENCE", "AI", "ML"],
)
def test_cse_umbrella(branch):
    assert branch_fit([branch]) == (True, False)


@pytest.mark.parametrize(
    "branch",
    ["ECE", "EEE", "EIE", "ETC", "E&TC", "E&I", "INSTRUMENTATION", "VLSI", "ELECTRONICS"],
)
def test_ece_umbrella(branch):
    assert branch_fit([branch]) == (False, True)


def test_all_branches_qualifies_both():
    assert branch_fit(["ALL_BRANCHES"]) == (True, True)


def test_non_target_branches_do_not_qualify():
    assert branch_fit(["MECH", "CIVIL", "CHEMICAL", "MBA"]) == (False, False)
