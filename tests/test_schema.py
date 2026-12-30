import pytest
from pydantic import ValidationError

from evalkit.schema import Case, Output, Score


def test_case_stores_fields():
    case = Case(
        id="cap-1",
        input={"prompt": "What is the capital of South Sudan?"},
        graders=["exact"],
    )
    assert case.id == "cap-1"
    assert case.input == {"prompt": "What is the capital of South Sudan?"}
    assert case.graders == ["exact"]


def test_case_requires_graders():
    with pytest.raises(ValidationError) as exc:
        Case(id="cap-1", input={"prompt": "What is the capital of South Sudan?"})

    error = exc.value.errors()[0]
    assert error["loc"] == ("graders",)
    assert error["type"] == "missing"


def test_case_rejects_empty_graders():
    with pytest.raises(ValidationError) as exc:
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=[],
        )

    error = exc.value.errors()[0]
    assert error["loc"] == ("graders",)
    assert error["type"] == "too_short"


@pytest.mark.parametrize("invalid_graders", ["exact", 123, None, False, {}, (), ""])
def test_case_rejects_non_list_graders(invalid_graders):
    with pytest.raises(ValidationError) as exc:
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=invalid_graders,
        )

    error = exc.value.errors()[0]
    assert error["loc"] == ("graders",)
    assert error["type"] == "list_type"


@pytest.mark.parametrize(
    "non_string_graders",
    [
        [123],
        [None],
        [False],
        ["exact", 123],
        ["exact", None, "contains"],
    ],
)
def test_case_rejects_non_string_graders(non_string_graders):
    with pytest.raises(ValidationError) as exc:
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=non_string_graders,
        )

    error = exc.value.errors()[0]
    assert error["loc"][0] == "graders"
    assert error["type"] == "string_type"


@pytest.mark.parametrize(
    "blank_names",
    [
        [""],
        ["   "],
        ["\t"],
        ["\n"],
        ["exact", ""],
        ["exact", "   "],
    ],
)
def test_case_rejects_blank_grader_names(blank_names):
    with pytest.raises(ValidationError) as exc:
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=blank_names,
        )

    error = exc.value.errors()[0]
    assert error["loc"][0] == "graders"
    assert error["type"] == "value_error"
    assert "blank" in error["msg"]


@pytest.mark.parametrize(
    "duplicate_graders",
    [
        ["exact", "exact"],
        ["exact", "contains", "exact"],
        ["judge", "judge", "judge"],
        ["exact", "contains", "contains"],
        ["exact", "EXACT"],
        ["exact", " exact "],
        [" EXACT ", "eXaCt"],
    ],
)
def test_case_rejects_duplicate_graders(duplicate_graders):
    with pytest.raises(ValidationError) as exc:
        Case(
            id="cap-1",
            input={"prompt": "What is the capital of South Sudan?"},
            graders=duplicate_graders,
        )

    error = exc.value.errors()[0]
    assert error["loc"] == ("graders",)
    assert error["type"] == "value_error"
    assert "duplicate" in error["msg"]


def test_case_normalizes_grader_names():
    case = Case(
        id="cap-1",
        input={"prompt": "What is the capital of South Sudan?"},
        graders=[" EXACT ", "Contains", "  Field_Match_F1"],
    )

    assert case.graders == ["exact", "contains", "field_match_f1"]


@pytest.mark.parametrize("invalid_id", [None, 123])
def test_case_rejects_non_string_id(invalid_id):
    with pytest.raises(ValidationError) as exc:
        Case(
            id=invalid_id,
            input={"prompt": "What is the capital of South Sudan?"},
            graders=["exact"],
        )

    error = exc.value.errors()[0]
    assert error["loc"] == ("id",)
    assert error["type"] == "string_type"


@pytest.mark.parametrize("blank_id", ["", "   "])
def test_case_rejects_blank_id(blank_id):
    with pytest.raises(ValidationError) as exc:
        Case(
            id=blank_id,
            input={"prompt": "What is the capital of South Sudan?"},
            graders=["exact"],
        )

    error = exc.value.errors()[0]
    assert error["loc"] == ("id",)
    assert error["type"] == "value_error"
    assert "blank" in error["msg"]


@pytest.mark.parametrize("invalid_input", [None, "prompt", []])
def test_case_rejects_invalid_input(invalid_input):
    with pytest.raises(ValidationError) as exc:
        Case(id="cap-1", input=invalid_input, graders=["exact"])

    error = exc.value.errors()[0]
    assert error["loc"] == ("input",)
    assert error["type"] == "dict_type"


@pytest.mark.parametrize("valid_input", [{}, {"amount": 500}])
def test_case_accepts_valid_input(valid_input):
    case = Case(id="cap-1", input=valid_input, graders=["exact"])
    assert case.input == valid_input


def test_case_rejects_non_string_input_key():
    with pytest.raises(ValidationError) as exc:
        Case(id="cap-1", input={1: "value"}, graders=["exact"])

    error = exc.value.errors()[0]
    assert error["loc"] == ("input", 1, "[key]")
    assert error["type"] == "string_type"


def test_json_preserves_case_id_and_input_when_normalizing_graders():
    case = Case.model_validate_json(
        '{"id":"Cap-A","input":{"prompt":"  Juba  "},"graders":[" EXACT "]}'
    )
    assert case.id == "Cap-A"
    assert case.input == {"prompt": "  Juba  "}
    assert case.graders == ["exact"]
    assert Case.model_validate_json(case.model_dump_json()) == case


def test_json_reports_all_invalid_fields_and_the_grader_index():
    with pytest.raises(ValidationError) as exc:
        Case.model_validate_json(
            '{"id":"  ","input":[],"graders":["exact",42],"graedrs":[]}'
        )

    assert {e["loc"]: e["type"] for e in exc.value.errors()} == {
        ("id",): "value_error",
        ("input",): "dict_type",
        ("graders", 1): "string_type",
        ("graedrs",): "extra_forbidden",
    }


@pytest.mark.parametrize("field", ["id", "input"])
def test_case_requires_id_and_input(field):
    data = {"id": "cap-1", "input": {}, "graders": ["exact"]}
    del data[field]

    with pytest.raises(ValidationError) as exc:
        Case.model_validate(data)

    error = exc.value.errors()[0]
    assert error["loc"] == (field,)
    assert error["type"] == "missing"


def test_case_has_default_expected():
    case = Case(id="cap-1", input={}, graders=["exact"])

    assert case.expected == {}


def test_case_has_default_tags():
    case = Case(id="cap-1", input={}, graders=["exact"])

    assert case.tags == []


def test_case_defaults_are_independent():
    first = Case(id="cap-1", input={}, graders=["exact"])
    second = Case(id="cap-2", input={}, graders=["exact"])

    first.expected["text"] = "Juba"
    first.tags.append("critical")

    assert second.expected == {}
    assert second.tags == []


def test_case_metadata_defaults():
    case = Case(id="cap-1", input={}, graders=["exact"])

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
    case = Case(id="budget-1", input={}, graders=["exact"])

    assert case.budget.max_latency_ms is None
    assert case.budget.max_cost_usd is None


def test_case_stores_budget():
    case = Case(
        id="budget-1",
        input={},
        graders=["exact"],
        budget={"max_latency_ms": 2000, "max_cost_usd": 0.02},
    )

    assert case.budget.max_latency_ms == 2000
    assert case.budget.max_cost_usd == 0.02


@pytest.mark.parametrize("field", ["max_latency_ms", "max_cost_usd"])
def test_case_rejects_negative_limits(field):
    with pytest.raises(ValidationError) as exc:
        Case(id="budget-1", input={}, graders=["exact"], budget={field: -1})

    assert exc.value.errors()[0]["loc"] == ("budget", field)


def test_output_defaults_to_unmeasured():
    output = Output(text="Juba")

    assert output.latency_ms is None
    assert output.tokens is None
    assert output.cost_usd is None
    assert output.tool_calls is None
    assert output.trace_id is None


def test_output_stores_measurements():
    output = Output(text="Juba", latency_ms=125.5, tokens=8, cost_usd=0.0)

    assert output.text == "Juba"
    assert output.latency_ms == 125.5
    assert output.tokens == 8
    assert output.cost_usd == 0.0


def test_output_keeps_latency_on_error():
    output = Output(error="Timeout", latency_ms=2000)

    assert output.text is None
    assert output.error == "Timeout"
    assert output.latency_ms == 2000


def test_output_accepts_empty_text():
    assert Output(text="").error is None


@pytest.mark.parametrize(
    ("text", "error"),
    [(None, None), ("Juba", "Timeout"), (None, ""), (None, "  ")],
)
def test_output_rejects_invalid_outcomes(text, error):
    with pytest.raises(ValueError, match="error"):
        Output(text=text, error=error)


@pytest.mark.parametrize("fields", [{"total": 99, "currency": "USD"}, {}])
def test_output_accepts_fields_without_text(fields):
    output = Output(fields=fields)

    assert output.fields == fields
    assert output.text is None


def test_output_accepts_text_and_fields():
    output = Output(text="Total is $99", fields={"total": 99})

    assert output.text == "Total is $99"
    assert output.fields == {"total": 99}


def test_output_rejects_fields_with_error():
    with pytest.raises(ValueError, match="error"):
        Output(fields={"total": 99}, error="Timeout")


def test_output_records_tool_calls():
    calls = [{"name": "read_invoice", "arguments": {"id": "INV-7"}}]
    output = Output(fields={"total": 99}, tool_calls=calls)

    assert output.tool_calls == calls


def test_output_keeps_trace_on_error():
    output = Output(error="Timeout", tool_calls=[], trace_id="trace-7")

    assert output.tool_calls == []
    assert output.trace_id == "trace-7"


@pytest.mark.parametrize("field", ["latency_ms", "cost_usd"])
@pytest.mark.parametrize("value", [-1, float("inf"), float("nan"), True, "2"])
def test_output_rejects_invalid_measurements(field, value):
    with pytest.raises(ValueError, match=field):
        Output(text="Juba", **{field: value})


@pytest.mark.parametrize("tokens", [-1, 1.5, True, "8"])
def test_output_rejects_invalid_tokens(tokens):
    with pytest.raises(ValueError, match="tokens"):
        Output(text="Juba", tokens=tokens)


def test_output_accepts_zero_measurements():
    output = Output(text="Juba", latency_ms=0, cost_usd=0, tokens=0)

    assert output.latency_ms == output.cost_usd == output.tokens == 0


def test_score_stores_grader_verdict():
    score = Score(grader="field_match_f1", value=0.8, passed=False, reason="Below 0.9")

    assert score.grader == "field_match_f1"
    assert score.value == 0.8
    assert score.passed is False
    assert score.reason == "Below 0.9"


@pytest.mark.parametrize("value", [-0.1, 1.1, float("nan"), True, "1"])
def test_score_rejects_invalid_values(value):
    with pytest.raises(ValueError, match="value"):
        Score(grader="exact", value=value, passed=False, reason="Mismatch")


def test_score_normalizes_grader():
    score = Score(grader=" Exact ", value=1.0, passed=True, reason="Match")

    assert score.grader == "exact"


@pytest.mark.parametrize("grader, error", [("  ", ValueError), (None, TypeError)])
def test_score_rejects_invalid_grader(grader, error):
    with pytest.raises(error, match="Grader name"):
        Score(grader=grader, value=1.0, passed=True, reason="Match")


@pytest.mark.parametrize("passed", [0, 1, "false", None])
def test_score_rejects_non_boolean_passed(passed):
    with pytest.raises(TypeError, match="passed"):
        Score(grader="exact", value=0.0, passed=passed, reason="Mismatch")


@pytest.mark.parametrize(
    "reason, error", [("", ValueError), ("  ", ValueError), (None, TypeError)]
)
def test_score_rejects_invalid_reason(reason, error):
    with pytest.raises(error, match="reason"):
        Score(grader="exact", value=0.0, passed=False, reason=reason)


def test_case_rejects_options_for_unselected_grader():
    with pytest.raises(ValidationError, match="unselected"):
        Case(
            id="cap-1",
            input={},
            graders=["text_match"],
            grader_options={"text_macth": {"ignore_case": True}},
        )
