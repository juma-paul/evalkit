from uuid import uuid7

from evalkit import store
from evalkit.schema import Output, Result, Run, Score


def test_save_and_load_run(tmp_path):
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


def test_open_db_creates_tables(tmp_path):
    db_path = tmp_path / "evalkit.db"

    with store.open_db(db_path) as db:
        rows = db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        tables = {row["name"] for row in rows}

        assert {"runs", "results"} <= tables
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    assert db_path.is_file()
