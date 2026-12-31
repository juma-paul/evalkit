"""Release decisions when a fix and a regression cancel out in the total."""

import pytest

from evalkit.report import check_gate
from evalkit.runner import evaluate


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
