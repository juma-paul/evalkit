from typer.testing import CliRunner

from evalkit.cli import app

runner = CliRunner()


def test_help_explains_what_evalkit_does():
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Compare evaluation runs" in result.output
    assert "regressions" in result.output
