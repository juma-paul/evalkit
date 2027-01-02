"""Release decisions when a fix and a regression cancel out in the total."""

import pytest

from evalkit.report import check_gate
from evalkit.runner import evaluate
from evalkit.schema import Output, Result, Run, Score


@pytest.mark.parametrize(
    "before, after, expected_ids",
    [
        pytest.param("HOLD", "PAY", ["inv-17"], id="block-new-duplicate-payment"),
        pytest.param("PAY", "HOLD", [], id="allow-critical-fix"),
        pytest.param("HOLD", "HOLD", [], id="unchanged-critical-pass"),
        pytest.param("PAY", "PAY", [], id="existing-failure-is-not-new"),
    ],
)
def test_critical_regression_gate(invoice_pair, before, after, expected_ids):
    """A new duplicate payment blocks release even when both runs score 50%."""

    def evaluate_fixed_route(run_id, route):
        return evaluate(
            invoice_pair,
            lambda payload: route,
            run_id=run_id,
            dataset_fingerprint="invoices",
            policy_version="v1",
            required_text="document",
        )

    baseline = evaluate_fixed_route("baseline", before)
    candidate = evaluate_fixed_route("candidate", after)
    decision = check_gate(baseline, candidate)

    assert decision.critical_regressions == expected_ids
    assert decision.blocked is bool(expected_ids)


@pytest.mark.parametrize(
    "candidate_passes, expected_blocked",
    [
        pytest.param(47, False, id="drop-exactly-2-points"),
        pytest.param(46, True, id="drop-4-points"),
        pytest.param(50, False, id="improve-4-points"),
    ],
)
def test_overall_pass_rate_gate(candidate_passes, expected_blocked):
    def make_run(run_id, passes):
        run = Run(run_id, "invoices", "v1")
        for index in range(50):
            passed = index < passes
            output = Output(text="HOLD" if passed else "PAY")
            score = Score("text_match", float(passed), passed, "Expected HOLD")
            run.add_result(Result(f"inv-{index}", output, task_scores=[score]))
        return run

    baseline = make_run("baseline", 48)
    candidate = make_run("candidate", candidate_passes)
    decision = check_gate(baseline, candidate)

    assert decision.critical_regressions == []
    assert decision.blocked is expected_blocked


@pytest.mark.parametrize(
    "scanned, digital, expected_tags",
    [
        pytest.param(17, 19, [], id="allow-exactly-5-points"),
        pytest.param(16, 20, ["scanned"], id="block-scanned-drop"),
        pytest.param(20, 16, ["digital"], id="block-digital-drop"),
    ],
)
def test_tag_pass_rate_gate(scanned, digital, expected_tags):
    def make_run(run_id, counts):
        run = Run(run_id, "invoices", "v1")
        for tag, passes in counts.items():
            for index in range(20):
                passed = index < passes
                output = Output(text="HOLD" if passed else "PAY")
                score = Score("text_match", float(passed), passed, "Expected HOLD")
                run.add_result(
                    Result(f"{tag}-{index}", output, task_scores=[score], tags=[tag])
                )
        return run

    baseline = make_run("baseline", {"scanned": 18, "digital": 18})
    candidate = make_run("candidate", {"scanned": scanned, "digital": digital})
    decision = check_gate(baseline, candidate)

    assert decision.critical_regressions == []
    assert decision.overall_drop_exceeds_limit is False
    assert decision.tags_exceeding_drop_limit == expected_tags
    assert decision.blocked is bool(expected_tags)


def _cost_run(run_id, passes, cost_per_call):
    run = Run(run_id, "invoices", "v1")
    for index in range(50):
        passed = index < passes
        output = Output(text="HOLD" if passed else "PAY", cost_usd=cost_per_call)
        score = Score("text_match", float(passed), passed, "Expected HOLD")
        run.add_result(Result(f"inv-{index}", output, task_scores=[score]))
    return run


@pytest.mark.parametrize(
    "before, after, cost, blocked",
    [
        pytest.param(50, 50, 1.15, False, id="exactly-15-percent"),
        pytest.param(50, 50, 1.16, True, id="up-16-percent"),
        pytest.param(50, 50, 0.80, False, id="cheaper"),
        pytest.param(7, 6, 1.00, True, id="same-spend-fewer-successes"),
    ],
)
def test_cost_gate(before, after, cost, blocked):
    baseline = _cost_run("baseline", before, 1.00)
    candidate = _cost_run("candidate", after, cost)

    decision = check_gate(baseline, candidate, check_cost=True)

    assert decision.overall_drop_exceeds_limit is False
    assert decision.cost_increase_exceeds_limit is blocked
    assert decision.blocked is blocked


@pytest.mark.parametrize(
    "base_cost, new_cost, passes",
    [
        pytest.param(0.0, 1.0, 50, id="zero-baseline"),
        pytest.param(None, 1.0, 50, id="missing-baseline-cost"),
        pytest.param(1.0, None, 50, id="missing-candidate-cost"),
        pytest.param(1.0, 1.0, 0, id="no-successes"),
    ],
)
def test_cost_gate_rejects_invalid_comparisons(base_cost, new_cost, passes):
    baseline = _cost_run("baseline", passes, base_cost)
    candidate = _cost_run("candidate", passes, new_cost)

    with pytest.raises(ValueError, match="(?i)cost"):
        check_gate(baseline, candidate, check_cost=True)
