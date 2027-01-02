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


def test_latency_summary_reports_all_percentiles(empty_run):
    # After sorting, each rank equals its latency in milliseconds.
    for ms in range(1000, 0, -1):
        empty_run.add_result(Result(f"inv-{ms}", Output(text="HOLD", latency_ms=ms)))

    assert report.latency_summary(empty_run) == report.LatencySummary(
        measured=1000,
        missing=0,
        mean_ms=500.5,
        p50_ms=500,
        p90_ms=900,
        p95_ms=950,
        p99_ms=990,
        p99_9_ms=999,
    )


@pytest.mark.parametrize(
    "latencies, measured, missing, expected",
    [
        ([], 0, 0, None),
        ([None, None], 0, 2, None),
        ([0.0], 1, 0, 0.0),
        ([12.5], 1, 0, 12.5),
    ],
    ids=["empty", "all-missing", "zero", "single"],
)
def test_latency_summary_with_at_most_one_timing(
    empty_run, latencies, measured, missing, expected
):
    for index, ms in enumerate(latencies):
        empty_run.add_result(Result(str(index), Output(text="HOLD", latency_ms=ms)))

    summary = report.latency_summary(empty_run)

    assert summary.measured == measured
    assert summary.missing == missing
    assert summary.mean_ms == expected
    assert summary.p50_ms == summary.p90_ms == summary.p95_ms == expected
    assert summary.p99_ms == summary.p99_9_ms == expected
    assert report.p95_latency_ms(empty_run) == expected


def test_latency_summary_includes_timeouts_and_skips_missing_timings(empty_run):
    empty_run.add_result(Result("fast", Output(text="PAY", latency_ms=100)))
    empty_run.add_result(Result("unknown", Output(text="HOLD")))
    empty_run.add_result(Result("slow", Output(error="TimeoutError", latency_ms=3000)))

    assert report.latency_summary(empty_run) == report.LatencySummary(
        measured=2,
        missing=1,
        mean_ms=1550,
        p50_ms=100,
        p90_ms=3000,
        p95_ms=3000,
        p99_ms=3000,
        p99_9_ms=3000,
    )


def test_usage_summary_counts_billed_failures(empty_run):
    paid = Output(text="PAY", cost_usd=0.02, tokens=120)
    failed = Output(error="TimeoutError", cost_usd=0.01, tokens=30)
    empty_run.add_result(Result("inv-1", paid))
    empty_run.add_result(Result("inv-2", failed))

    usage = report.usage_summary(empty_run)

    assert usage.known_cost_usd == pytest.approx(0.03)
    assert usage.known_tokens == 150
    assert usage.cases_missing_cost == 0
    assert usage.cases_missing_tokens == 0


def test_usage_summary_tracks_cost_and_tokens_independently(empty_run):
    empty_run.add_result(Result("inv-1", Output(text="PAY", cost_usd=0.0)))
    empty_run.add_result(Result("inv-2", Output(text="HOLD", tokens=0)))
    empty_run.add_result(Result("inv-3", Output(text="PAY", tokens=40)))

    usage = report.usage_summary(empty_run)

    assert usage.known_cost_usd == 0.0
    assert usage.known_tokens == 40
    assert usage.cases_missing_cost == 2
    assert usage.cases_missing_tokens == 1


@pytest.mark.parametrize("case_count", [0, 2], ids=["empty", "all-missing"])
def test_usage_summary_returns_none_without_measurements(empty_run, case_count):
    for index in range(case_count):
        empty_run.add_result(Result(str(index), Output(text="HOLD")))

    usage = report.usage_summary(empty_run)

    assert usage.known_cost_usd is None
    assert usage.known_tokens is None
    assert usage.cases_missing_cost == case_count
    assert usage.cases_missing_tokens == case_count


def test_cost_per_successful_task_uses_task_verdicts(empty_run):
    matched = Score("text_match", 1.0, True, "Correct route")
    failed = Score("text_match", 0.0, False, "Timed out")
    over_budget = Score("cost_budget", 0.0, False, "Over budget")

    paid = Output(text="PAY", cost_usd=0.02)
    held = Output(text="HOLD", cost_usd=0.05)
    timeout = Output(error="TimeoutError", cost_usd=0.01)
    probe = Output(text="OK", cost_usd=0.50)

    empty_run.add_result(Result("inv-1", paid, task_scores=[matched]))
    empty_run.add_result(
        Result("inv-2", held, task_scores=[matched], operational_scores=[over_budget])
    )
    empty_run.add_result(Result("inv-3", timeout, task_scores=[failed]))
    empty_run.add_result(Result("probe", probe, operational_scores=[over_budget]))

    assert report.cost_per_successful_task_usd(empty_run) == pytest.approx(0.04)


@pytest.mark.parametrize(
    "tasks, expected",
    [
        ([], None),
        ([(0.03, False)], None),
        ([(None, True)], None),
        ([(0.02, True), (None, False)], None),
        ([(0.0, True)], 0.0),
    ],
    ids=["empty", "no-success", "missing-cost", "partial-cost", "free"],
)
def test_cost_per_successful_task_edge_cases(empty_run, tasks, expected):
    for index, (cost, passed) in enumerate(tasks):
        output = Output(text="PAY", cost_usd=cost)
        score = Score("text_match", float(passed), passed, "Checked route")
        empty_run.add_result(Result(str(index), output, task_scores=[score]))

    assert report.cost_per_successful_task_usd(empty_run) == expected
