"""The grader decides what counts as passing, including partial-credit scores."""

import pytest

from evalkit.schema import Score


def test_score_preserves_a_failing_verdict_for_partial_credit():
    score = Score(grader="field_match_f1", value=0.8, passed=False, reason="Below 0.9")

    assert score.grader == "field_match_f1"
    assert score.value == 0.8
    assert score.passed is False
    assert score.reason == "Below 0.9"


@pytest.mark.parametrize(
    "value",
    [-0.1, 1.1, float("nan"), True, "1"],
    ids=["below-zero", "above-one", "nan", "boolean", "numeric-string"],
)
def test_score_rejects_invalid_values(value):
    with pytest.raises(ValueError, match="value"):
        Score(grader="text_match", value=value, passed=False, reason="Mismatch")


def test_score_normalizes_the_grader_name():
    score = Score(grader=" Text_Match ", value=1.0, passed=True, reason="Match")

    assert score.grader == "text_match"


@pytest.mark.parametrize(
    "grader, error", [("  ", ValueError), (None, TypeError)], ids=["blank", "missing"]
)
def test_score_rejects_invalid_grader(grader, error):
    with pytest.raises(error, match="Grader name"):
        Score(grader=grader, value=1.0, passed=True, reason="Match")


@pytest.mark.parametrize(
    "passed", [0, 1, "false", None], ids=["zero", "one", "string", "missing"]
)
def test_score_requires_a_boolean_verdict(passed):
    with pytest.raises(TypeError, match="passed"):
        Score(grader="text_match", value=0.0, passed=passed, reason="Mismatch")


@pytest.mark.parametrize(
    "reason, error",
    [("", ValueError), ("  ", ValueError), (None, TypeError)],
    ids=["empty", "whitespace", "missing"],
)
def test_score_rejects_invalid_reason(reason, error):
    with pytest.raises(error, match="reason"):
        Score(grader="text_match", value=0.0, passed=False, reason=reason)
