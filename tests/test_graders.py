import pytest
from pydantic import ValidationError

from evalkit.graders import build_default_registry, text_match
from evalkit.schema import Case, Output


@pytest.mark.parametrize(
    "text, passed",
    [("Juba", True), ("Khartoum", False), ("juba", False), ("Juba ", False)],
)
def test_text_match(text, passed):
    case = Case(id="cap-1", input={}, graders=["text_match"], expected={"text": "Juba"})
    score = text_match(case, Output(text=text))

    assert score.grader == "text_match"
    assert score.passed is passed
    assert score.value == (1.0 if passed else 0.0)


@pytest.mark.parametrize(
    "expected, error", [({}, ValueError), ({"text": 42}, TypeError)]
)
def test_text_match_requires_expected_text(expected, error):
    case = Case(id="cap-1", input={}, graders=["text_match"], expected=expected)

    with pytest.raises(error, match=r"expected\.text"):
        text_match(case, Output(text="Juba"))


@pytest.mark.parametrize(
    "expected, output, passed",
    [
        (" Juba", Output(text="JUBA\n"), True),
        ("Juba", Output(text="Juba."), False),
        ("New York", Output(text="New  York"), False),
        ("", Output(text=""), True),
        ("", Output(fields={}), False),
    ],
)
def test_text_match_both_options(expected, output, passed):
    case = Case(
        id="text-1",
        input={},
        graders=["text_match"],
        expected={"text": expected},
        grader_options={"text_match": {"ignore_case": True, "strip_whitespace": True}},
    )
    grade = build_default_registry().resolve(case.graders[0])
    score = grade(case, output)

    assert score.grader == "text_match"
    assert score.passed is passed
    assert score.value == (1.0 if passed else 0.0)


@pytest.mark.parametrize(
    "options, text, passed",
    [
        ({"ignore_case": True}, "juba", True),
        ({"ignore_case": True}, "Juba ", False),
        ({"strip_whitespace": True}, " Juba ", True),
        ({"strip_whitespace": True}, "juba", False),
    ],
)
def test_text_match_switches(options, text, passed):
    case = Case(
        id="cap-1",
        input={},
        graders=["text_match"],
        expected={"text": "Juba"},
        grader_options={"text_match": options},
    )
    assert text_match(case, Output(text=text)).passed is passed


@pytest.mark.parametrize("options", [{"ignore_case": "false"}, {"ignore_cse": True}])
def test_text_match_rejects_bad_options(options):
    case = Case(
        id="cap-1",
        input={},
        graders=["text_match"],
        expected={"text": "Juba"},
        grader_options={"text_match": options},
    )
    with pytest.raises(ValidationError):
        text_match(case, Output(text="Juba"))
