import pytest

from evalkit.report import compare_runs
from evalkit.runner import evaluate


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
