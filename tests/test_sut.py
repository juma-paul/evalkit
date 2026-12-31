import pytest

from evalkit import sut
from evalkit.graders import text_match
from evalkit.schema import Case, Output


def test_run_sut_passes_only_case_input():
    """The system must answer without seeing the answer key or grading options."""
    prompt = "What is the capital of South Sudan?"
    case = Case(
        id="cap-1",
        input={"prompt": prompt},
        graders=["text_match"],
        expected={"text": "Juba"},
        grader_options={"text_match": {"ignore_case": True}},
    )
    calls = []

    def answer_question(payload):
        calls.append(payload.copy())
        return "Juba"

    output = sut.run_sut(case, answer_question)

    assert calls == [{"prompt": prompt}]
    assert output.text == "Juba"


@pytest.mark.parametrize(
    "payload",
    [{}, {"prompt": 42}, {"prompt": " "}],
    ids=["missing", "non-text", "blank"],
)
def test_invalid_prompt_prevents_call(payload):
    case = Case(id="bad", input=payload, graders=["text_match"])

    def should_not_run(data):
        pytest.fail("The system was called")

    with pytest.raises(ValueError, match="prompt"):
        sut.run_sut(case, should_not_run)


def test_paying_a_duplicate_fails_text_match(duplicate_invoice):
    def approve_payment(payload):
        return "PAY"

    output = sut.run_sut(duplicate_invoice, approve_payment, required_text="document")
    assert text_match(duplicate_invoice, output).passed is False


@pytest.fixture
def payable_invoice():
    return Case(
        id="inv-1",
        input={"document": "invoice.pdf"},
        graders=["text_match"],
        expected={"text": "PAY"},
    )


@pytest.mark.parametrize("times_out", [False, True], ids=["success", "timeout"])
def test_run_sut_measures_latency(monkeypatch, times_out, payable_invoice):
    """Include time spent waiting on a failed call in the latency measurements."""
    # Advance a controlled clock so scheduler delays cannot change this assertion.
    now = 10.0
    monkeypatch.setattr(sut, "perf_counter", lambda: now)

    def router(payload):
        nonlocal now
        now += 0.125
        if times_out:
            raise TimeoutError("Invoice router timed out")
        return "PAY"

    output = sut.run_sut(payable_invoice, router, required_text="document")

    assert output.error == ("TimeoutError" if times_out else None)
    assert output.latency_ms == 125.0


@pytest.mark.parametrize(
    "tokens, cost_usd",
    [(120, 0.003), (0, 0.0), (120, None)],
    ids=["paid", "free", "cost-unknown"],
)
def test_run_sut_preserves_usage(tokens, cost_usd, payable_invoice):
    """Missing billing data must remain distinct from a confirmed zero charge."""

    def router(payload):
        return Output(text="PAY", tokens=tokens, cost_usd=cost_usd)

    output = sut.run_sut(payable_invoice, router, required_text="document")

    assert output.text == "PAY"
    assert output.tokens == tokens
    assert output.cost_usd == cost_usd
    assert output.latency_ms is not None
