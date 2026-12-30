import pytest

from evalkit.graders import exact
from evalkit.schema import Case, Output


@pytest.mark.parametrize(
    "text, passed",
    [("Juba", True), ("Khartoum", False), ("juba", False), ("Juba ", False)],
)
def test_exact(text, passed):
    case = Case(id="cap-1", input={}, graders=["exact"], expected={"text": "Juba"})
    score = exact(case, Output(text=text))

    assert score.grader == "exact"
    assert score.passed is passed
    assert score.value == (1.0 if passed else 0.0)


@pytest.mark.parametrize(
    "expected, error", [({}, ValueError), ({"text": 42}, TypeError)]
)
def test_exact_requires_expected_text(expected, error):
    case = Case(id="cap-1", input={}, graders=["exact"], expected=expected)

    with pytest.raises(error, match=r"expected\.text"):
        exact(case, Output(text="Juba"))
