import json

from typer.testing import CliRunner

from evalkit.cli import app
from evalkit.store import load_run, open_db

runner = CliRunner()


def test_help_explains_what_evalkit_does():
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Compare evaluation runs" in result.output
    assert "regressions" in result.output


def test_run_help_explains_required_inputs():
    result = runner.invoke(app, ["run", "--help"])

    assert result.exit_code == 0
    assert "dataset" in result.output.lower()
    assert "--system" in result.output
    assert "--db" in result.output


def test_run_evaluates_and_saves_invoices(tmp_path, invoice_pair):
    dataset = tmp_path / "invoices.jsonl"
    db = tmp_path / "evalkit.db"

    dataset.write_text(
        "".join(case.model_dump_json() + "\n" for case in invoice_pair),
        encoding="utf-8",
    )

    result = runner.invoke(
        app, ["run", str(dataset), "--system", "demo-pay", "--db", str(db)]
    )

    assert result.exit_code == 0
    assert db.is_file()

    with open_db(db) as conn:
        (row,) = conn.execute("SELECT run_id FROM runs")

    run = load_run(db, row["run_id"])

    assert run.run_id in result.stdout
    assert run.results["inv-17"].overall_passed is False
    assert run.results["inv-18"].overall_passed is True


def test_run_returns_machine_readable_json(tmp_path, duplicate_invoice):
    dataset = tmp_path / "invoices.jsonl"
    db = tmp_path / "evalkit.db"

    dataset.write_text(
        duplicate_invoice.model_dump_json() + "\n",
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["run", str(dataset), "--system", "demo-pay", "--db", str(db), "--json"],
    )

    assert result.exit_code == 0

    summary = json.loads(result.stdout)

    assert summary["passed"] == 0
    assert summary["total"] == 1

    run = load_run(db, summary["run_id"])
    assert run.results[duplicate_invoice.id].overall_passed is False


def test_list_shows_saved_runs_newest_first(tmp_path, duplicate_invoice):
    dataset = tmp_path / "invoices.jsonl"
    db = tmp_path / "evalkit.db"
    dataset.write_text(duplicate_invoice.model_dump_json() + "\n", encoding="utf-8")

    def save_invoice_run():
        result = runner.invoke(
            app,
            ["run", str(dataset), "--system", "demo-pay", "--db", str(db), "--json"],
        )
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)["run_id"]

    older = save_invoice_run()
    newer = save_invoice_run()

    result = runner.invoke(app, ["list", "--db", str(db)])

    assert result.exit_code == 0, result.output
    assert newer in result.stdout
    assert older in result.stdout
    assert result.stdout.index(newer) < result.stdout.index(older)
