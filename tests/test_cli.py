import json

import pytest
from typer.testing import CliRunner

from evalkit.cli import app
from evalkit.runner import evaluate
from evalkit.schema import Output, Run
from evalkit.store import load_run, open_db, save_run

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


def test_list_returns_json_newest_first(tmp_path):
    db = tmp_path / "evalkit.db"

    for run_id in ("older", "newer"):
        run = Run(run_id=run_id, dataset_fingerprint="invoices", policy_version="v1")
        save_run(db, run)

    result = runner.invoke(app, ["list", "--db", str(db), "--json"])

    assert result.exit_code == 0, result.output

    runs = json.loads(result.stdout)

    assert [run["run_id"] for run in runs] == ["newer", "older"]
    assert all(run["saved_at"] for run in runs)


def test_list_returns_empty_json_array_when_no_runs_exist(tmp_path):
    db = tmp_path / "evalkit.db"

    with open_db(db):
        pass  # Create the tables without saving any runs.

    result = runner.invoke(app, ["list", "--db", str(db), "--json"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == []


@pytest.fixture
def invoice_db(tmp_path, invoice_pair):
    return _save_invoice_runs(tmp_path, invoice_pair)


@pytest.fixture
def tagged_invoice_db(tmp_path, invoice_pair):
    duplicate, valid = invoice_pair
    duplicate.tags = ["scanned", "international"]
    valid.tags = ["digital"]
    return _save_invoice_runs(tmp_path, invoice_pair)


def _save_invoice_runs(tmp_path, invoice_pair):
    db = tmp_path / "evalkit.db"

    def save_version(run_id, route):
        run = evaluate(
            invoice_pair,
            lambda payload: route,
            run_id=run_id,
            dataset_fingerprint="invoices",
            policy_version="v1",
            required_text="document",
        )
        save_run(db, run)

    save_version("baseline", "HOLD")
    save_version("candidate", "PAY")
    save_version("all-failed", "REVIEW")
    save_version("base-cost", Output(text="HOLD", cost_usd=0.50))
    save_version("at-limit", Output(text="HOLD", cost_usd=0.575))
    save_version("over-limit", Output(text="HOLD", cost_usd=0.58))
    return db


def test_diff_shows_what_broke_and_what_improved(invoice_db):
    result = runner.invoke(
        app, ["diff", "baseline", "candidate", "--db", str(invoice_db)]
    )

    assert result.exit_code == 0, result.output

    lines = result.stdout.lower().splitlines()

    assert any("regression" in line and "inv-17" in line for line in lines)
    assert any("improvement" in line and "inv-18" in line for line in lines)


@pytest.mark.parametrize(
    "candidate, regressions, improvements",
    [
        ("candidate", ["inv-17"], ["inv-18"]),
        ("baseline", [], []),
    ],
    ids=["one-regression-one-fix", "unchanged"],
)
def test_diff_returns_json(invoice_db, candidate, regressions, improvements):
    result = runner.invoke(
        app, ["diff", "baseline", candidate, "--db", str(invoice_db), "--json"]
    )

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {
        "regressions": regressions,
        "improvements": improvements,
    }


def test_gate_blocks_critical_regression(invoice_db):
    result = runner.invoke(
        app,
        ["gate", "baseline", "candidate", "--db", str(invoice_db)],
        color=False,
    )

    assert result.exit_code == 1, result.output

    output = result.stdout.lower()

    assert "blocked" in output
    assert "critical regression" in output
    assert "inv-17" in output


@pytest.mark.parametrize(
    "candidate, exit_code, blocked, critical_ids",
    [
        ("candidate", 1, True, ["inv-17"]),
        ("baseline", 0, False, []),
    ],
    ids=["blocked", "allowed"],
)
def test_gate_returns_json(invoice_db, candidate, exit_code, blocked, critical_ids):
    result = runner.invoke(
        app, ["gate", "baseline", candidate, "--db", str(invoice_db), "--json"]
    )

    assert result.exit_code == exit_code, result.output

    decision = json.loads(result.stdout)

    assert decision["blocked"] is blocked
    assert decision["critical_regressions"] == critical_ids
    assert decision["overall_drop_exceeds_limit"] is False


def test_gate_json_reports_unknown_run_on_stderr(invoice_db):
    result = runner.invoke(
        app, ["gate", "baseline", "missing", "--db", str(invoice_db), "--json"]
    )

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Unknown run ID" in result.stderr


def test_gate_explains_overall_pass_rate_drop(invoice_db):
    result = runner.invoke(
        app, ["gate", "candidate", "all-failed", "--db", str(invoice_db)], color=False
    )

    assert result.exit_code == 1
    output = result.stdout.lower()
    assert "blocked" in output
    assert "overall pass rate" in output
    assert "2 percentage points" in output
    assert "critical regression" not in output


@pytest.mark.parametrize(
    "before, critical_ids",
    [
        pytest.param("candidate", [], id="overall-only"),
        pytest.param("baseline", ["inv-17"], id="both-reasons"),
    ],
)
def test_gate_json_reports_overall_drop(invoice_db, before, critical_ids):
    result = runner.invoke(
        app, ["gate", before, "all-failed", "--db", str(invoice_db), "--json"]
    )

    assert result.exit_code == 1
    decision = json.loads(result.stdout)
    assert decision["blocked"] is True
    assert decision["critical_regressions"] == critical_ids
    assert decision["overall_drop_exceeds_limit"] is True


def test_gate_prints_allowed_for_unchanged_run(invoice_db):
    result = runner.invoke(
        app, ["gate", "baseline", "baseline", "--db", str(invoice_db)], color=False
    )

    assert result.exit_code == 0
    assert "ALLOWED" in result.stdout


def test_gate_names_blocking_tags(tagged_invoice_db):
    result = runner.invoke(
        app,
        ["gate", "baseline", "candidate", "--db", str(tagged_invoice_db)],
        color=False,
    )

    assert result.exit_code == 1
    output = result.stdout.lower()
    assert "blocked" in output
    assert "scanned" in output
    assert "international" in output
    assert "digital" not in output
    assert "5 percentage points" in output


@pytest.mark.parametrize(
    "candidate, exit_code, expected_tags",
    [
        ("candidate", 1, ["international", "scanned"]),
        ("baseline", 0, []),
    ],
)
def test_gate_json_lists_blocking_tags(
    tagged_invoice_db, candidate, exit_code, expected_tags
):
    result = runner.invoke(
        app, ["gate", "baseline", candidate, "--db", str(tagged_invoice_db), "--json"]
    )

    assert result.exit_code == exit_code
    decision = json.loads(result.stdout)
    assert decision["blocked"] is bool(expected_tags)
    assert decision["critical_regressions"] == []
    assert decision["overall_drop_exceeds_limit"] is False
    assert decision["tags_exceeding_drop_limit"] == expected_tags


def test_gate_explains_cost_increase(invoice_db):
    result = runner.invoke(
        app,
        ["gate", "base-cost", "over-limit", "--db", str(invoice_db), "--check-cost"],
        color=False,
    )

    assert result.exit_code == 1
    output = result.stdout.lower()
    assert "blocked" in output
    assert "cost per successful task" in output
    assert "15%" in output


@pytest.mark.parametrize(
    "candidate, flags, exit_code, expected",
    [
        pytest.param("over-limit", [], 0, None, id="disabled"),
        pytest.param("at-limit", ["--check-cost"], 0, False, id="allowed"),
        pytest.param("over-limit", ["--check-cost"], 1, True, id="blocked"),
    ],
)
def test_gate_cost_json(invoice_db, candidate, flags, exit_code, expected):
    result = runner.invoke(
        app,
        ["gate", "base-cost", candidate, "--db", str(invoice_db), "--json", *flags],
    )

    assert result.exit_code == exit_code
    decision = json.loads(result.stdout)
    assert decision["blocked"] is (exit_code == 1)
    assert decision["cost_increase_exceeds_limit"] is expected


def test_gate_rejects_missing_cost(invoice_db):
    args = ["gate", "baseline", "baseline", "--db", str(invoice_db)]
    result = runner.invoke(app, [*args, "--check-cost", "--json"])

    assert result.exit_code == 2
    assert result.stdout == ""
    assert "complete task costs" in result.stderr.lower()
