"""Response, error and measurement rules for a single system call."""

import pytest

from evalkit.schema import Output


def test_output_defaults_to_unmeasured():
    """An unreported cost must never look like a free request."""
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
    """An empty string is a response that a grader can evaluate."""
    assert Output(text="").error is None


@pytest.mark.parametrize(
    ("text", "error"),
    [(None, None), ("Juba", "Timeout"), (None, ""), (None, "  ")],
    ids=["no-outcome", "response-and-error", "empty-error", "blank-error"],
)
def test_output_rejects_invalid_outcomes(text, error):
    with pytest.raises(ValueError, match="error"):
        Output(text=text, error=error)


@pytest.mark.parametrize(
    "fields", [{"total": 99, "currency": "USD"}, {}], ids=["invoice", "empty-fields"]
)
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
@pytest.mark.parametrize(
    "value",
    [-1, float("inf"), float("nan"), True, "2"],
    ids=["negative", "infinite", "nan", "boolean", "numeric-string"],
)
def test_output_rejects_invalid_measurements(field, value):
    """Reject booleans too, since Python would otherwise count True as one."""
    with pytest.raises(ValueError, match=field):
        Output(text="Juba", **{field: value})


@pytest.mark.parametrize(
    "tokens",
    [-1, 1.5, True, "8"],
    ids=["negative", "fractional", "boolean", "numeric-string"],
)
def test_output_rejects_invalid_tokens(tokens):
    with pytest.raises(ValueError, match="tokens"):
        Output(text="Juba", tokens=tokens)


def test_output_accepts_zero_measurements():
    output = Output(text="Juba", latency_ms=0, cost_usd=0, tokens=0)

    assert output.latency_ms == output.cost_usd == output.tokens == 0
