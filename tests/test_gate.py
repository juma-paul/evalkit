import pytest

from evalkit.report import check_gate
from evalkit.runner import evaluate
from evalkit.schema import Case


@pytest.mark.parametrize(
    "before, after, expected_ids",
    [
        ("HOLD", "PAY", ["inv-17"]),
        ("PAY", "HOLD", []),
        ("HOLD", "HOLD", []),
        ("PAY", "PAY", []),
    ],
)
def test_critical_regression_gate(before, after, expected_ids):
    cases = [
        Case(
            id="inv-17",
            input={"document": "duplicate.pdf"},
            graders=["text_match"],
            expected={"text": "HOLD"},
            tags=["critical"],
        ),
        Case(
            id="inv-18",
            input={"document": "valid.pdf"},
            graders=["text_match"],
            expected={"text": "PAY"},
        ),
    ]

    def run(run_id, route):
        return evaluate(
            cases,
            lambda payload: route,
            run_id=run_id,
            dataset_fingerprint="invoices",
            policy_version="v1",
            required_text="document",
        )

    baseline = run("baseline", before)
    candidate = run("candidate", after)
    decision = check_gate(baseline, candidate)

    assert decision.critical_regressions == expected_ids
    assert decision.blocked is bool(expected_ids)
