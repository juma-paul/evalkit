# EvalKit

A Python library for answering a release question. Which previously correct cases did a prompt or model change break?

EvalKit is in development. The current package validates evaluation cases and resolves named grading functions. Dataset loading, evaluation runs, reports and CI gating are planned.

## Get started

Install Python 3.14 and uv. From a fresh clone, run these commands.

```sh
uv sync --locked
uv run pytest -q
```

## Define a case and find its grader

Run this example with `uv run python` from the repository root.

```python
from evalkit.registry import GraderRegistry
from evalkit.schema import Case


def exact(actual: str, expected: str) -> bool:
    return actual == expected


registry = GraderRegistry()
registry.register("exact", exact)

case = Case(
    id="capital-001",
    input={"prompt": "What is the capital of South Sudan?"},
    graders=[" EXACT "],
)
grade = registry.resolve(case.graders[0])

assert grade("Juba", "Juba")
assert not grade("Khartoum", "Juba")
```

The example supplies the grading function. Each registry owns its functions. Registering a name twice raises an error and preserves the original function.

## Development checks

```sh
uv run ruff format --check
uv run ruff check
uv run mypy
uv run pytest -q
```

Mypy checks the package under `src/`. Ruff and pytest also cover the tests, which deliberately pass invalid values to exercise validation.
