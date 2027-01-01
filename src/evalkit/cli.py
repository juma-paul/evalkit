import typer

app = typer.Typer(
    name="evalkit",
    no_args_is_help=True,
    rich_markup_mode="rich",
)


@app.callback()
def root() -> None:
    """Compare evaluation runs and detect regressions."""


def main() -> None:
    app()
