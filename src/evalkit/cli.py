import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Annotated
from uuid import uuid7

import typer
from rich.console import Console
from rich.table import Table

from evalkit.report import (
    MAX_COST_INCREASE_PERCENT,
    MAX_OVERALL_DROP_POINTS,
    MAX_TAG_DROP_POINTS,
    check_gate,
    compare_runs,
)
from evalkit.runner import evaluate
from evalkit.schema import fingerprint_dataset, load_dataset
from evalkit.store import list_runs, load_run, save_run
from evalkit.sut import System

app = typer.Typer(
    name="evalkit",
    no_args_is_help=True,
    rich_markup_mode="rich",
)


@app.callback()
def root() -> None:
    """Compare evaluation runs and detect regressions."""


def _demo_pay(_payload: dict[str, object]) -> str:
    """Approve every invoice, including duplicates."""
    return "PAY"


SYSTEMS: dict[str, tuple[System, str]] = {
    "demo-pay": (_demo_pay, "document"),
}


@app.command()
def run(
    dataset: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, readable=True)
    ],
    system: Annotated[str, typer.Option(help="Name of the system to evaluate.")],
    db: Annotated[Path, typer.Option(help="SQLite database for saved runs.")] = Path(
        "evalkit.db"
    ),
    json_output: Annotated[
        bool, typer.Option("--json", help="Print the run summary as JSON.")
    ] = False,
) -> None:
    """Evaluate a JSONL dataset and save the run."""
    if system not in SYSTEMS:
        raise typer.BadParameter(f"Unknown system: {system}", param_hint="--system")

    adapter, required_text = SYSTEMS[system]

    try:
        cases = load_dataset(dataset)
        run = evaluate(
            cases,
            adapter,
            run_id=str(uuid7()),
            dataset_fingerprint=fingerprint_dataset(dataset),
            policy_version="v1",
            required_text=required_text,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="dataset") from exc

    save_run(db, run)

    passed = sum(result.overall_passed is True for result in run.results.values())
    if json_output:
        summary = {
            "run_id": run.run_id,
            "passed": passed,
            "total": len(run.results),
        }
        typer.echo(json.dumps(summary))
        return

    typer.echo(f"Run ID: {run.run_id}")
    typer.echo(f"Passed: {passed}/{len(run.results)}")


@app.command("list")
def list_command(
    db: Annotated[
        Path, typer.Option(exists=True, dir_okay=False, readable=True)
    ] = Path("evalkit.db"),
    json_output: Annotated[
        bool, typer.Option("--json", help="Print saved runs as JSON.")
    ] = False,
) -> None:
    """List saved runs, newest first."""
    runs = list_runs(db)
    if json_output:
        records = [
            {"run_id": run_id, "saved_at": saved_at} for run_id, saved_at in runs
        ]
        typer.echo(json.dumps(records))
        return
    if not runs:
        typer.echo("No saved runs.")
        return

    console = Console(markup=False)

    if console.width < 64:
        for run_id, saved_at in runs:
            typer.echo(f"{run_id}  {saved_at}")
        return

    table = Table("Run ID", "Saved at (UTC)", header_style="bold cyan")

    for run_id, saved_at in runs:
        table.add_row(run_id, saved_at)

    console.print(table)


@app.command()
def diff(
    baseline: str,
    candidate: str,
    db: Annotated[
        Path, typer.Option(exists=True, dir_okay=False, readable=True)
    ] = Path("evalkit.db"),
    json_output: Annotated[
        bool, typer.Option("--json", help="Print the run comparison as JSON.")
    ] = False,
) -> None:
    """Show which cases regressed or improved between two saved runs."""
    try:
        before = load_run(db, baseline)
        after = load_run(db, candidate)
        changes = compare_runs(before, after)
    except (KeyError, ValueError) as exc:
        typer.echo(f"Cannot compare runs: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if json_output:
        typer.echo(json.dumps(asdict(changes)))
        return

    if not changes.regressions and not changes.improvements:
        typer.echo("No changes in case verdicts.")
        return

    table = Table("Case", "Change", header_style="bold cyan")

    for case_id in changes.regressions:
        table.add_row(case_id, "Regression", style="red")

    for case_id in changes.improvements:
        table.add_row(case_id, "Improvement", style="green")

    Console(markup=False).print(table)


@app.command()
def gate(
    baseline: str,
    candidate: str,
    db: Annotated[
        Path, typer.Option(exists=True, dir_okay=False, readable=True)
    ] = Path("evalkit.db"),
    json_output: Annotated[
        bool, typer.Option("--json", help="Print the gate decision as JSON.")
    ] = False,
    check_cost: Annotated[
        bool,
        typer.Option(
            "--check-cost",
            help=(
                "Block if cost per successful task rises by more than "
                f"{MAX_COST_INCREASE_PERCENT}%."
            ),
        ),
    ] = False,
) -> None:
    """Check critical regressions, pass rates and optionally cost per success."""
    try:
        before = load_run(db, baseline)
        after = load_run(db, candidate)
        decision = check_gate(before, after, check_cost=check_cost)
    except (KeyError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Cannot evaluate gate: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    if json_output:
        summary = {
            "blocked": decision.blocked,
            "critical_regressions": decision.critical_regressions,
            "overall_drop_exceeds_limit": decision.overall_drop_exceeds_limit,
            "tags_exceeding_drop_limit": decision.tags_exceeding_drop_limit,
            "cost_increase_exceeds_limit": decision.cost_increase_exceeds_limit,
        }
        typer.echo(json.dumps(summary))
        raise typer.Exit(code=1 if decision.blocked else 0)
    console = Console(markup=False)

    if decision.blocked:
        console.print("BLOCKED", style="bold red")
        for case_id in decision.critical_regressions:
            console.print(f"  {case_id} — critical regression")

        if decision.overall_drop_exceeds_limit:
            console.print(
                "  Overall pass rate dropped by more than "
                f"{MAX_OVERALL_DROP_POINTS} percentage points"
            )

        for tag in decision.tags_exceeding_drop_limit:
            console.print(
                f"  {tag} — pass rate dropped by more than "
                f"{MAX_TAG_DROP_POINTS} percentage points"
            )

        if decision.cost_increase_exceeds_limit:
            console.print(
                "  Cost per successful task increased by more than "
                f"{MAX_COST_INCREASE_PERCENT}%"
            )

        raise typer.Exit(code=1)

    console.print("ALLOWED — all gate checks passed", style="bold green")


def main() -> None:
    app()
