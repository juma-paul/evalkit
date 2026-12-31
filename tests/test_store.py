from unittest.mock import Mock
from uuid import uuid7

from evalkit import store
from evalkit.report import compare_runs
from evalkit.runner import evaluate
from evalkit.schema import Output, Result, Run, Score


def test_save_and_load_run_preserves_scores_and_measurements(tmp_path):
    """A reviewer must see the exact decision recorded during the original run."""
    db_path = tmp_path / "evalkit.db"
    run = Run(
        run_id=str(uuid7()),
        dataset_fingerprint="invoices",
        policy_version="v1",
    )
    result = Result(
        case_id="inv-17",
        output=Output(text="PAY", latency_ms=125.0, tokens=120, cost_usd=0.003),
        task_scores=[Score("text_match", 0.0, False, "Text mismatch")],
        tags=["critical"],
    )
    run.add_result(result)

    store.save_run(db_path, run)
    assert db_path.is_file()

    restored = store.load_run(db_path, run.run_id)

    assert restored == run
    assert restored.results["inv-17"].overall_passed is False


def test_open_db_creates_tables_and_enables_foreign_keys(tmp_path):
    db_path = tmp_path / "evalkit.db"

    with store.open_db(db_path) as db:
        rows = db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        tables = {row["name"] for row in rows}

        assert {"runs", "results"} <= tables
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    assert db_path.is_file()


def test_compare_saved_runs_without_new_calls(tmp_path, duplicate_invoice):
    """Replaying a regression must preserve the evidence without extra model calls."""
    db_path = tmp_path / "evalkit.db"

    def evaluate_router(router):
        return evaluate(
            [duplicate_invoice],
            router,
            run_id=str(uuid7()),
            dataset_fingerprint="invoices",
            policy_version="v1",
            required_text="document",
        )

    old_router = Mock(return_value="HOLD")
    new_router = Mock(return_value="PAY")
    baseline = evaluate_router(old_router)
    candidate = evaluate_router(new_router)
    original_diff = compare_runs(baseline, candidate)

    store.save_run(db_path, baseline)
    store.save_run(db_path, candidate)

    saved_diff = compare_runs(
        store.load_run(db_path, baseline.run_id),
        store.load_run(db_path, candidate.run_id),
    )

    assert saved_diff == original_diff
    assert saved_diff.regressions == ["inv-17"]
    old_router.assert_called_once_with(duplicate_invoice.input)
    new_router.assert_called_once_with(duplicate_invoice.input)
