import pytest

from evalkit import report
from evalkit.report import compare_runs
from evalkit.runner import evaluate
from evalkit.schema import Output, Result, Run, Score


@pytest.mark.parametrize(
    "route, regressions, improvements",
    [
        pytest.param("PAY", ["inv-17"], ["inv-18"], id="one-regression-one-fix"),
        pytest.param("HOLD", [], [], id="unchanged-verdicts"),
    ],
)
def test_compare_runs_by_case_id(invoice_pair, route, regressions, improvements):
    """Changing the order of results must never change which invoice regressed."""
    baseline = evaluate(
        invoice_pair,
        lambda payload: "HOLD",
        run_id="baseline",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )
    candidate = evaluate(
        list(reversed(invoice_pair)),
        lambda payload: route,
        run_id="candidate",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )

    diff = compare_runs(baseline, candidate)

    assert diff.regressions == regressions
    assert diff.improvements == improvements


def test_pass_rates_count_only_assessed_cases(invoice_pair):
    duplicate = invoice_pair[0]
    duplicate.graders.append("cost_budget")
    duplicate.budget.max_cost_usd = 0.02

    def router(payload):
        if payload["document"] == "duplicate.pdf":
            return Output(text="HOLD", cost_usd=0.03)
        return Output(text="PAY", cost_usd=0.01)

    run = evaluate(
        invoice_pair,
        router,
        run_id="cost-check",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )

    rates = report.pass_rates(run)

    assert (rates.task.passed, rates.task.total) == (2, 2)
    assert (rates.operational.passed, rates.operational.total) == (0, 1)
    assert (rates.overall.passed, rates.overall.total) == (1, 2)
    assert rates.overall.rate == 0.5


@pytest.fixture
def empty_run():
    return Run(run_id="test", dataset_fingerprint="invoices", policy_version="v1")


def test_empty_run_has_no_pass_rates(empty_run):
    rates = report.pass_rates(empty_run)

    for metric in (rates.task, rates.operational, rates.overall):
        assert (metric.passed, metric.total) == (0, 0)
        assert metric.rate is None


def test_failed_task_without_operational_checks(empty_run):
    result = Result(
        case_id="inv-17",
        output=Output(text="PAY"),
        task_scores=[Score("text_match", 0.0, False, "Expected HOLD")],
    )
    empty_run.add_result(result)

    rates = report.pass_rates(empty_run)

    assert rates.task.rate == 0.0
    assert rates.operational.total == 0
    assert rates.operational.rate is None
    assert rates.overall.rate == 0.0


def test_pass_rates_reject_missing_overall_verdict(empty_run):
    empty_run.add_result(Result(case_id="inv-17", output=Output(text="HOLD")))

    with pytest.raises(ValueError, match="Missing verdict for inv-17"):
        report.pass_rates(empty_run)


def test_pass_rates_count_each_invoice_once_per_tag(invoice_pair):
    duplicate, valid = invoice_pair
    duplicate.tags = ["invoices", "critical"]
    valid.tags = ["invoices", "standard"]

    run = evaluate(
        invoice_pair,
        lambda payload: "PAY",
        run_id="tag-check",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )

    rates = report.pass_rates(run)

    assert rates.overall == report.PassRate(passed=1, total=2)
    assert rates.by_tag == {
        "invoices": report.PassRate(passed=1, total=2),
        "critical": report.PassRate(passed=0, total=1),
        "standard": report.PassRate(passed=1, total=1),
    }


@pytest.mark.parametrize(
    "failed_tags, tag_total",
    [
        (["invoices", "invoices"], 2),
        ([], 1),
    ],
    ids=["duplicate-tag", "untagged"],
)
def test_tags_do_not_distort_pass_rates(invoice_pair, failed_tags, tag_total):
    duplicate, valid = invoice_pair
    duplicate.tags = failed_tags
    valid.tags = ["invoices"]

    run = evaluate(
        invoice_pair,
        lambda payload: "PAY",
        run_id="tag-edge-cases",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )

    rates = report.pass_rates(run)

    assert rates.overall == report.PassRate(passed=1, total=2)
    assert rates.by_tag == {"invoices": report.PassRate(passed=1, total=tag_total)}


def test_p95_latency_uses_nearest_rank(empty_run):
    # Slowest first so the calculation must handle unsorted measurements.
    latencies = [5000] * 5 + [2000] + [100] * 94

    for index, latency_ms in enumerate(latencies, start=1):
        result = Result(
            case_id=f"inv-{index}",
            output=Output(text="HOLD", latency_ms=latency_ms),
            task_scores=[Score("text_match", 1.0, True, "Matched")],
        )
        empty_run.add_result(result)

    assert report.p95_latency_ms(empty_run) == 2000
