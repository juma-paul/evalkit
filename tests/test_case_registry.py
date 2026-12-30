import pytest

from evalkit.registry import GraderRegistry
from evalkit.schema import Case

SPELLINGS = ["exact", "EXACT", " exact "]


@pytest.mark.parametrize("registered", SPELLINGS)
@pytest.mark.parametrize("requested", SPELLINGS)
def test_case_and_registry_agree_on_grader_names(registered, requested):
    def exact(actual, expected):
        return actual == expected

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
