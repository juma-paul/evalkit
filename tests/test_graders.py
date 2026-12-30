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
)
def test_contains(expected, output, options, passed):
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


@pytest.mark.parametrize("text", ["", "   "])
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
)
def test_contains_forbid(output, passed, reason):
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
def test_contains_mode_is_per_case(mode):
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
