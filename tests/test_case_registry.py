import pytest

from evalkit.graders import build_default_registry, text_match
from evalkit.registry import GraderRegistry
from evalkit.schema import Case, Output

SPELLINGS = [
    pytest.param("text_match", id="canonical"),
    pytest.param("TEXT_MATCH", id="uppercase"),
    pytest.param(" text_match ", id="padded"),
]


@pytest.mark.parametrize("registered", SPELLINGS)
@pytest.mark.parametrize("requested", SPELLINGS)
def test_case_and_registry_agree_on_grader_names(registered, requested):
    """Check every combination of registration spelling and case spelling."""
    registry = GraderRegistry()
    registry.register(registered, text_match)
    case = Case(id="cap-1", input={}, graders=[requested])

    assert case.graders == ["text_match"]
    assert registry.resolve(case.graders[0]) is text_match
    assert registry.resolve(requested) is text_match


def test_case_accepts_custom_names_until_registry_lookup():
    """Projects may supply their own graders after cases have been loaded."""
    case = Case(id="cap-2", input={}, graders=[" CUSTOM "])
    registry = GraderRegistry()

    with pytest.raises(KeyError, match="Unknown grader: custom"):
        registry.resolve(case.graders[0])


@pytest.mark.parametrize(
    "text, passed",
    [("Juba", True), ("Khartoum", False)],
    ids=["matching-answer", "wrong-answer"],
)
def test_default_registry_runs_text_match(text, passed):
    case = Case(
        id="cap-1", input={}, graders=[" TEXT_MATCH "], expected={"text": "Juba"}
    )
    registry = build_default_registry()
    grade = registry.resolve(case.graders[0])

    assert grade is text_match
    assert grade(case, Output(text=text)).passed is passed
