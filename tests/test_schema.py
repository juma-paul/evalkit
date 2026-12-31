"""Check the input contract before the runner looks up graders or calls a system."""

import pytest
from pydantic import ValidationError

from evalkit.schema import Case


def _validation_error(**overrides):
    """Change one part of a valid case so each test isolates a specific rule."""
    data = {
        "id": "cap-1",
        "input": {"prompt": "What is the capital of South Sudan?"},
        "graders": ["text_match"],
    }
    with pytest.raises(ValidationError) as exc:
        Case.model_validate(data | overrides)
    return exc.value.errors()[0]


def test_case_stores_fields():
    case = Case(
        id="cap-1",
        input={"prompt": "What is the capital of South Sudan?"},
        graders=["text_match"],
    )
    assert case.id == "cap-1"
    assert case.input == {"prompt": "What is the capital of South Sudan?"}
    assert case.graders == ["text_match"]


def test_case_requires_graders():
    with pytest.raises(ValidationError) as exc:
        Case(id="cap-1", input={"prompt": "What is the capital of South Sudan?"})

    error = exc.value.errors()[0]
    assert error["loc"] == ("graders",)
    assert error["type"] == "missing"


def test_case_rejects_empty_graders():
    """An empty list leaves the runner with no way to judge the response."""
    error = _validation_error(graders=[])

    assert error["loc"] == ("graders",)
    assert error["type"] == "too_short"


@pytest.mark.parametrize(
    "invalid_graders",
    ["text_match", 123, None, False, {}, (), ""],
    ids=[
        "single-name",
        "integer",
        "none",
        "boolean",
        "mapping",
        "tuple",
        "empty-string",
    ],
)
def test_case_rejects_non_list_graders(invalid_graders):
    error = _validation_error(graders=invalid_graders)

    assert error["loc"] == ("graders",)
    assert error["type"] == "list_type"


@pytest.mark.parametrize(
    "non_string_graders",
    [
        [123],
        [None],
        [False],
        ["text_match", 123],
        ["text_match", None, "contains"],
    ],
    ids=["integer", "none", "boolean", "second-item", "middle-item"],
)
def test_case_rejects_non_string_graders(non_string_graders):
    error = _validation_error(graders=non_string_graders)

    assert error["loc"][0] == "graders"
    assert error["type"] == "string_type"


@pytest.mark.parametrize(
    "blank_names",
    [
        [""],
        ["   "],
        ["\t"],
        ["\n"],
        ["text_match", ""],
        ["text_match", "   "],
    ],
    ids=["empty", "spaces", "tab", "newline", "empty-second", "blank-second"],
)
def test_case_rejects_blank_grader_names(blank_names):
    error = _validation_error(graders=blank_names)

    assert error["loc"][0] == "graders"
    assert error["type"] == "value_error"
    assert "blank" in error["msg"]


@pytest.mark.parametrize(
    "duplicate_graders",
    [
        ["text_match", "text_match"],
        ["text_match", "contains", "text_match"],
        ["judge", "judge", "judge"],
        ["text_match", "contains", "contains"],
        ["text_match", "TEXT_MATCH"],
        ["text_match", " text_match "],
        [" TEXT_MATCH ", "TeXt_MaTcH"],
    ],
    ids=[
        "adjacent",
        "nonadjacent",
        "three-copies",
        "repeated-second",
        "case",
        "padding",
        "mixed-case-padding",
    ],
)
def test_case_rejects_duplicate_graders(duplicate_graders):
    """Check uniqueness after normalization so one grader cannot run twice."""
    error = _validation_error(graders=duplicate_graders)

    assert error["loc"] == ("graders",)
    assert error["type"] == "value_error"
    assert "duplicate" in error["msg"]


def test_case_normalizes_grader_names():
    case = Case(
        id="cap-1",
        input={"prompt": "What is the capital of South Sudan?"},
        graders=[" TEXT_MATCH ", "Contains", "  Field_Match_F1"],
    )

    assert case.graders == ["text_match", "contains", "field_match_f1"]


@pytest.mark.parametrize("invalid_id", [None, 123])
def test_case_rejects_non_string_id(invalid_id):
    error = _validation_error(id=invalid_id)

    assert error["loc"] == ("id",)
    assert error["type"] == "string_type"


@pytest.mark.parametrize("blank_id", ["", "   "], ids=["empty", "spaces"])
def test_case_rejects_blank_id(blank_id):
    error = _validation_error(id=blank_id)

    assert error["loc"] == ("id",)
    assert error["type"] == "value_error"
    assert "blank" in error["msg"]


@pytest.mark.parametrize(
    "invalid_input", [None, "prompt", []], ids=["none", "string", "list"]
)
def test_case_rejects_invalid_input(invalid_input):
    error = _validation_error(input=invalid_input)

    assert error["loc"] == ("input",)
    assert error["type"] == "dict_type"


@pytest.mark.parametrize("valid_input", [{}, {"amount": 500}], ids=["empty", "invoice"])
def test_case_accepts_project_specific_payloads(valid_input):
    """The adapter knows which input keys its system requires."""
    case = Case(id="cap-1", input=valid_input, graders=["text_match"])
    assert case.input == valid_input


def test_case_rejects_non_string_input_key():
    error = _validation_error(input={1: "value"})

    assert error["loc"] == ("input", 1, "[key]")
    assert error["type"] == "string_type"


def test_json_preserves_case_id_and_input_when_normalizing_graders():
    case = Case.model_validate_json(
        '{"id":"Cap-A","input":{"prompt":"  Juba  "},"graders":[" TEXT_MATCH "]}'
    )
    assert case.id == "Cap-A"
    assert case.input == {"prompt": "  Juba  "}
    assert case.graders == ["text_match"]
    assert Case.model_validate_json(case.model_dump_json()) == case


def test_json_reports_all_invalid_fields_and_the_grader_index():
    with pytest.raises(ValidationError) as exc:
        Case.model_validate_json(
            '{"id":"  ","input":[],"graders":["text_match",42],"graedrs":[]}'
        )

    assert {e["loc"]: e["type"] for e in exc.value.errors()} == {
        ("id",): "value_error",
        ("input",): "dict_type",
        ("graders", 1): "string_type",
        ("graedrs",): "extra_forbidden",
    }


@pytest.mark.parametrize("field", ["id", "input"])
def test_case_requires_id_and_input(field):
    data = {"id": "cap-1", "input": {}, "graders": ["text_match"]}
    del data[field]

    with pytest.raises(ValidationError) as exc:
        Case.model_validate(data)

    error = exc.value.errors()[0]
    assert error["loc"] == (field,)
    assert error["type"] == "missing"


def test_case_has_default_expected():
    case = Case(id="cap-1", input={}, graders=["text_match"])

    assert case.expected == {}


def test_case_has_default_tags():
    case = Case(id="cap-1", input={}, graders=["text_match"])

    assert case.tags == []


def test_mutating_one_case_keeps_other_case_defaults_intact():
    first = Case(id="cap-1", input={}, graders=["text_match"])
    second = Case(id="cap-2", input={}, graders=["text_match"])

    first.expected["text"] = "Juba"
    first.tags.append("critical")

    assert second.expected == {}
    assert second.tags == []


def test_case_metadata_defaults():
    case = Case(id="cap-1", input={}, graders=["text_match"])

    assert case.rubric is None
    assert case.source is None
    assert case.notes == ""


def test_case_stores_metadata():
    case = Case(
        id="cap-1",
        input={},
        graders=["judge"],
        rubric="Answer accurately",
        source="human",
        notes="Geography evaluation",
    )

    assert case.rubric == "Answer accurately"
    assert case.source == "human"
    assert case.notes == "Geography evaluation"


def test_case_defaults_to_no_limits():
    case = Case(id="budget-1", input={}, graders=["text_match"])

    assert case.budget.max_latency_ms is None
    assert case.budget.max_cost_usd is None


def test_case_stores_latency_and_cost_limits():
    case = Case(
        id="budget-1",
        input={},
        graders=["text_match"],
        budget={"max_latency_ms": 2000, "max_cost_usd": 0.02},
    )

    assert case.budget.max_latency_ms == 2000
    assert case.budget.max_cost_usd == 0.02


@pytest.mark.parametrize("field", ["max_latency_ms", "max_cost_usd"])
def test_case_rejects_negative_limits(field):
    with pytest.raises(ValidationError) as exc:
        Case(id="budget-1", input={}, graders=["text_match"], budget={field: -1})

    assert exc.value.errors()[0]["loc"] == ("budget", field)


def test_case_rejects_options_for_unselected_grader():
    """A misspelled option key must not silently change how an answer is scored."""
    with pytest.raises(ValidationError, match="unselected"):
        Case(
            id="cap-1",
            input={},
            graders=["text_match"],
            grader_options={"text_macth": {"ignore_case": True}},
        )
