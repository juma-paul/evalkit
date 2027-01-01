import json
from pathlib import Path
from typing import Annotated
from uuid import uuid7

import typer
from rich.console import Console
from rich.table import Table

from evalkit.runner import evaluate
from evalkit.schema import fingerprint_dataset, load_dataset
from evalkit.store import list_runs, save_run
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


def main() -> None:
    app()
