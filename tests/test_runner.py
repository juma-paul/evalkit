import pytest

from evalkit import sut
from evalkit.runner import evaluate, run_batch
from evalkit.schema import Case, Score


def test_bad_second_case_prevents_all_calls():
    """An invalid answer key must stop the batch before we pay for the first call."""
    first = Case(
        id="inv-1",
        input={"document": "a.pdf"},
        graders=["text_match"],
        expected={"text": "HOLD"},
    )
    second = Case(id="inv-2", input={"document": "b.pdf"}, graders=["text_match"])

    def unexpected_router_call(payload):
        pytest.fail("The invoice router must not run")

    with pytest.raises(ValueError, match=r"inv-2.*expected\.text"):
        run_batch([first, second], unexpected_router_call, required_text="document")


@pytest.mark.parametrize(
    "change, problem",
    [
        ({"id": "a"}, "Duplicate case ID"),
        ({"input": {"prompt": " "}}, "prompt"),
        ({"graders": ["text_match", "unknown"]}, "Unknown grader"),
        ({"expected": {"text": 42}}, r"expected\.text"),
        ({"grader_options": {"text_match": {"ignore_case": "no"}}}, "ignore_case"),
        ({"graders": ["contains"], "expected": {"text": " "}}, "nonblank"),
        (
            {"graders": ["contains"], "grader_options": {"contains": {"mode": "bad"}}},
            "mode",
        ),
    ],
    ids=[
        "duplicate-id",
        "blank-prompt",
        "unknown-second-grader",
        "non-text-answer",
        "invalid-ignore-case",
        "empty-substring",
        "unknown-contains-mode",
    ],
)
def test_invalid_batch_makes_zero_calls(change, problem):
    data = {
        "id": "b",
        "input": {"prompt": "Capital of South Sudan?"},
        "graders": ["text_match"],
        "expected": {"text": "Juba"},
    }
    first = Case.model_validate(data | {"id": "a"})
    second = Case.model_validate(data | change)

    def unexpected_system_call(payload):
        pytest.fail("The system must not run")

    with pytest.raises(ValueError, match=problem):
        run_batch([first, second], unexpected_system_call)


def test_valid_batch_calls_each_case_once_in_input_order():
    cases = [
        Case(
            id=ref,
            input={"document": doc},
            graders=["text_match"],
            expected={"text": route},
        )
        for ref, doc, route in [("inv-1", "a.pdf", "HOLD"), ("inv-2", "b.pdf", "PAY")]
    ]
    calls = []

    def router(payload):
        calls.append(payload.copy())
        return "HOLD" if payload["document"] == "a.pdf" else "PAY"

    outputs = run_batch(cases, router, required_text="document")

    assert calls == [{"document": "a.pdf"}, {"document": "b.pdf"}]
    assert set(outputs) == {"inv-1", "inv-2"}
    assert outputs["inv-1"].text == "HOLD"
    assert outputs["inv-2"].text == "PAY"


def test_run_batch_rejects_empty_input():
    with pytest.raises(ValueError, match="empty"):
        run_batch([], lambda payload: "Juba")


def test_evaluate_keeps_original_text_when_grading_ignores_case():
    """Normalization belongs to the grader. The stored output preserves the response."""
    case = Case(
        id="cap-1",
        input={"prompt": "Capital of South Sudan?"},
        graders=["text_match"],
        expected={"text": "Juba"},
        grader_options={"text_match": {"ignore_case": True}},
        tags=["critical"],
    )
    calls = []

    def answer(payload):
        calls.append(payload.copy())
        return "juba"

    run = evaluate(
        [case],
        answer,
        run_id="baseline",
        dataset_fingerprint="test-dataset",
        policy_version="v1",
    )

    assert calls == [{"prompt": "Capital of South Sudan?"}]
    assert list(run.results) == ["cap-1"]

    result = run.results["cap-1"]
    assert result.output.text == "juba"
    assert result.tags == ["critical"]
    assert result.task_scores == [Score("text_match", 1.0, True, "Text matched")]
    assert result.task_success is True
    assert result.operational_compliance is None
    assert result.overall_passed is True


def test_evaluate_continues_after_timeout():
    """Keep the timed-out invoice in the denominator and grade the next one."""
    cases = [
        Case(
            id=ref,
            input={"document": doc},
            graders=["text_match"],
            expected={"text": "PAY"},
        )
        for ref, doc in [("inv-1", "slow.pdf"), ("inv-2", "fast.pdf")]
    ]

    def router(payload):
        if payload["document"] == "slow.pdf":
            raise TimeoutError("Invoice router timed out")
        return "PAY"

    run = evaluate(
        cases,
        router,
        run_id="timeout-test",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )

    assert set(run.results) == {"inv-1", "inv-2"}
    assert run.results["inv-1"].output.error == "TimeoutError"
    assert run.results["inv-1"].overall_passed is False
    assert run.results["inv-2"].overall_passed is True


@pytest.mark.parametrize(
    "grader, field",
    [("latency_budget", "max_latency_ms"), ("cost_budget", "max_cost_usd")],
)
def test_missing_budget_limit_prevents_call(grader, field):
    case = Case(id="inv-17", input={"document": "duplicate.pdf"}, graders=[grader])

    def router(payload):
        pytest.fail("The router should never be called")

    with pytest.raises(ValueError, match=field):
        run_batch([case], router, required_text="document")


def test_evaluate_correct_but_slow_invoice(monkeypatch, duplicate_invoice):
    duplicate_invoice.graders.append("latency_budget")
    duplicate_invoice.budget.max_latency_ms = 2000

    # Simulate a call starting at 10 seconds and ending at 13.
    ticks = iter([10.0, 13.0])
    monkeypatch.setattr(sut, "perf_counter", lambda: next(ticks))

    run = evaluate(
        [duplicate_invoice],
        lambda payload: "HOLD",
        run_id="slow-router",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )

    result = run.results[duplicate_invoice.id]

    assert result.output.latency_ms == 3000
    assert result.task_success is True
    assert result.operational_compliance is False
    assert result.overall_passed is False
