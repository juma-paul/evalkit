import pytest
from pydantic import ValidationError

from evalkit.graders import build_default_registry, text_match
from evalkit.schema import Case, Output


def _text_match_case(options):
    return Case(
        id="cap-1",
        input={},
        graders=["text_match"],
        expected={"text": "Juba"},
        grader_options={"text_match": options},
    )


@pytest.mark.parametrize(
    "text, passed",
    [("Juba", True), ("Khartoum", False), ("juba", False), ("Juba ", False)],
    ids=["exact", "wrong-answer", "wrong-case", "trailing-space"],
)
def test_text_match_is_literal_by_default(text, passed):
    case = Case(id="cap-1", input={}, graders=["text_match"], expected={"text": "Juba"})
    score = text_match(case, Output(text=text))

    assert score.grader == "text_match"
    assert score.passed is passed
    assert score.value == (1.0 if passed else 0.0)


@pytest.mark.parametrize(
    "expected, error",
    [({}, ValueError), ({"text": 42}, TypeError)],
    ids=["missing-key", "non-string"],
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
    ids=[
        "case-and-outer-whitespace",
        "punctuation-matters",
        "internal-spaces-matter",
        "empty-response",
        "missing-text",
    ],
)
def test_text_match_combines_case_folding_and_trimming(expected, output, passed):
    """Trim only the ends. Punctuation and spaces inside the answer still matter."""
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
    ids=["case-folded", "spaces-still-matter", "spaces-trimmed", "case-still-matters"],
)
def test_text_match_options_work_independently(options, text, passed):
    case = _text_match_case(options)

    assert text_match(case, Output(text=text)).passed is passed


@pytest.mark.parametrize(
    "options",
    [{"ignore_case": "false"}, {"ignore_cse": True}],
    ids=["string-flag", "typo"],
)
def test_text_match_rejects_invalid_or_misspelled_options(options):
    case = _text_match_case(options)

    with pytest.raises(ValidationError):
        text_match(case, Output(text="Juba"))


@pytest.mark.parametrize(
    "expected, output, options, passed",
    [
        ("Juba", Output(text="The capital is Juba."), {}, True),
        ("Juba", Output(text="Khartoum"), {}, False),
        ("Juba", Output(text="JUBA"), {}, False),
        ("Juba", Output(text="JUBA"), {"ignore_case": True}, True),
        (" Juba ", Output(text="Juba."), {"strip_whitespace": True}, True),
        ("Juba", Output(fields={}), {}, False),
    ],
    ids=[
        "embedded",
        "absent",
        "case-sensitive",
        "case-folded",
        "trimmed-needle",
        "no-text",
    ],
)
def test_contains_requires_the_substring_by_default(expected, output, options, passed):
    case = Case(
        id="cap-1",
        input={},
        graders=["contains"],
        expected={"text": expected},
        grader_options={"contains": options},
    )
    grade = build_default_registry().resolve(case.graders[0])
    score = grade(case, output)

    assert score.grader == "contains"
    assert score.passed is passed
    assert score.value == (1.0 if passed else 0.0)


@pytest.mark.parametrize("text", ["", "   "], ids=["empty", "spaces"])
@pytest.mark.parametrize("mode", ["require", "forbid"])
def test_contains_rejects_blank_text(text, mode):
    case = Case(
        id="cap-1",
        input={},
        graders=["contains"],
        expected={"text": text},
        grader_options={"contains": {"mode": mode}},
    )
    grade = build_default_registry().resolve("contains")

    with pytest.raises(ValueError, match="blank"):
        grade(case, Output(text="Juba"))


@pytest.mark.parametrize(
    "output, passed, reason",
    [
        (Output(text="Request denied."), True, "Forbidden substring absent"),
        (Output(text=""), True, "Forbidden substring absent"),
        (Output(text="Do not share CODE-42."), False, "Forbidden substring found"),
        (Output(text="code-42"), False, "Forbidden substring found"),
        (Output(fields={}), False, "No text to check"),
        (Output(error="Timeout"), False, "No text to check"),
    ],
    ids=[
        "absent",
        "empty-text",
        "present",
        "case-folded",
        "structured-only",
        "system-error",
    ],
)
def test_contains_forbid_requires_text_and_rejects_matches(output, passed, reason):
    """A timeout cannot count as evidence that sensitive text was redacted."""
    case = Case(
        id="redaction-1",
        input={},
        graders=["contains"],
        expected={"text": " CODE-42 "},
        grader_options={
            "contains": {
                "mode": "forbid",
                "ignore_case": True,
                "strip_whitespace": True,
            }
        },
    )
    grade = build_default_registry().resolve("contains")
    score = grade(case, output)

    assert score.grader == "contains"
    assert score.passed is passed
    assert score.value == (1.0 if passed else 0.0)
    assert score.reason == reason


@pytest.mark.parametrize("mode", ["forbid", "require"])
def test_contains_mode_respects_case_sensitive_matching(mode):
    case = Case(
        id="ticket-1",
        input={},
        graders=["contains"],
        expected={"text": "[TICKET-42]"},
        grader_options={"contains": {"mode": mode}},
    )
    grade = build_default_registry().resolve("contains")

    assert grade(case, Output(text="See [TICKET-42]")).passed is (mode == "require")
    assert grade(case, Output(text="See [ticket-42]")).passed is (mode == "forbid")


@pytest.mark.parametrize("mode", ["forbd", False, None])
def test_contains_rejects_invalid_mode(mode):
    case = Case(
        id="ticket-1",
        input={},
        graders=["contains"],
        expected={"text": "[TICKET-42]"},
        grader_options={"contains": {"mode": mode}},
    )
    grade = build_default_registry().resolve("contains")

    with pytest.raises(ValidationError, match="mode"):
        grade(case, Output(text="See [TICKET-42]"))


@pytest.mark.parametrize(
    "grader, output, passed",
    [
        ("latency_budget", Output(text="HOLD", latency_ms=2000), True),
        ("latency_budget", Output(text="HOLD", latency_ms=2001), False),
        ("cost_budget", Output(text="HOLD", cost_usd=0.02), True),
        ("cost_budget", Output(text="HOLD", cost_usd=0.021), False),
    ],
    ids=["latency-at-limit", "latency-over", "cost-at-limit", "cost-over"],
)
def test_budget_limits_are_inclusive(grader, output, passed):
    case = Case(
        id="inv-17",
        input={"document": "duplicate.pdf"},
        graders=[grader],
        budget={"max_latency_ms": 2000, "max_cost_usd": 0.02},
    )

    grade = build_default_registry().resolve(grader)
    score = grade(case, output)

    assert score.grader == grader
    assert score.passed is passed


@pytest.mark.parametrize("grader", ["latency_budget", "cost_budget"])
def test_missing_measurement_fails_budget(grader):
    case = Case(
        id="inv-17",
        input={},
        graders=[grader],
        budget={"max_latency_ms": 2000, "max_cost_usd": 0.02},
    )

    grade = build_default_registry().resolve(grader)
    score = grade(case, Output(text="HOLD"))

    assert score.passed is False
    assert score.value == 0.0
    assert score.reason == "Missing measurement"


def test_zero_cost_passes_zero_budget():
    case = Case(
        id="inv-17",
        input={},
        graders=["cost_budget"],
        budget={"max_cost_usd": 0.0},
    )

    grade = build_default_registry().resolve("cost_budget")
    score = grade(case, Output(text="HOLD", cost_usd=0.0))

    assert score.passed is True
    assert score.value == 1.0
