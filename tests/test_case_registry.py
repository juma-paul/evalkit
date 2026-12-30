import pytest

from evalkit.graders import build_default_registry, exact
from evalkit.registry import GraderRegistry
from evalkit.schema import Case, Output

SPELLINGS = ["exact", "EXACT", " exact "]


@pytest.mark.parametrize("registered", SPELLINGS)
@pytest.mark.parametrize("requested", SPELLINGS)
def test_case_and_registry_agree_on_grader_names(registered, requested):

    registry = GraderRegistry()
    registry.register(registered, exact)
    case = Case(id="cap-1", input={}, graders=[requested])

    assert case.graders == ["exact"]
    assert registry.resolve(case.graders[0]) is exact
    assert registry.resolve(requested) is exact


def test_case_can_describe_a_grader_before_registration():
    case = Case(id="cap-2", input={}, graders=[" CUSTOM "])
    registry = GraderRegistry()

    with pytest.raises(KeyError, match="Unknown grader: custom"):
        registry.resolve(case.graders[0])


@pytest.mark.parametrize("text, passed", [("Juba", True), ("Khartoum", False)])
def test_default_registry_runs_exact(text, passed):
    case = Case(id="cap-1", input={}, graders=[" EXACT "], expected={"text": "Juba"})
    registry = build_default_registry()
    grade = registry.resolve(case.graders[0])

    assert grade is exact
    assert grade(case, Output(text=text)).passed is passed
