import pytest

from evalkit.report import compare_runs
from evalkit.runner import evaluate
from evalkit.schema import Case


@pytest.mark.parametrize(
    "route, regressions, improvements",
    [
        ("PAY", ["inv-17"], ["inv-18"]),
        ("HOLD", [], []),
    ],
)
def test_compare_runs_by_case_id(route, regressions, improvements):
    cases = [
        Case(
            id=ref,
            input={"document": f"{ref}.pdf"},
            graders=["text_match"],
            expected={"text": expected},
        )
        for ref, expected in [("inv-17", "HOLD"), ("inv-18", "PAY")]
    ]
    baseline = evaluate(
        cases,
        lambda payload: "HOLD",
        run_id="baseline",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )
    candidate = evaluate(
        list(reversed(cases)),
        lambda payload: route,
        run_id="candidate",
        dataset_fingerprint="invoices",
        policy_version="v1",
        required_text="document",
    )

    diff = compare_runs(baseline, candidate)

    assert diff.regressions == regressions
    assert diff.improvements == improvements
