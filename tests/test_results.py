import pytest

from evalkit.schema import Output, Result, Run, Score


def test_correct_but_slow_invoice_fails_overall():
    """A correct routing decision can still miss the customer's deadline."""
    result = Result(
        case_id="inv-17",
        output=Output(text="HOLD", latency_ms=3000),
        task_scores=[Score("text_match", 1.0, True, "Matched")],
        operational_scores=[Score("latency_budget", 0.0, False, "Over 2 seconds")],
    )

    assert result.task_success is True
    assert result.operational_compliance is False
    assert result.overall_passed is False


def test_missing_checks_are_unassessed():
    """A case with no checks has no verdict. A task alone can still pass."""
    result = Result(case_id="cap-1", output=Output(text="Juba"))

    assert result.overall_passed is None
    result.task_scores.append(Score("text_match", 1.0, True, "Matched"))
    assert result.operational_compliance is None
    assert result.overall_passed is True


def test_system_error_fails_case_without_scores():
    result = Result(case_id="cap-1", output=Output(error="Timeout"))

    assert result.overall_passed is False


def test_run_rejects_a_second_result_for_the_same_case():
    run = Run(run_id="run-1", dataset_fingerprint="abc", policy_version="v1")
    result = Result(case_id="cap-1", output=Output(text="Juba"))

    run.add_result(result)
    assert run.results["cap-1"] is result

    with pytest.raises(ValueError, match="Duplicate"):
        run.add_result(result)
