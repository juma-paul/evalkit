# EvalKit

EvalKit helps developers investigate which previously correct cases a prompt or model change broke.

**In development.** The current package validates individual cases and resolves named grading functions. Dataset loading, evaluation runs, reports and CI gating are planned.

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

## Why validate a case at creation?

A case can come from a Python caller or a line of JSON. Both paths use the same strict Pydantic model. Only three fields are accepted today.

| Field | Rule |
| --- | --- |
| `id` | Nonblank string. The original spelling and case are preserved. |
| `input` | Dictionary with string keys. The system adapter will check project-specific fields. |
| `graders` | Nonempty list of strings. Names are stripped and lowercased before checking for blanks and duplicates. |

A misspelled field or invalid value raises `pydantic.ValidationError`. Each error includes its location. For example, this line identifies the second grader as the problem.

```python
from pydantic import ValidationError

from evalkit.schema import Case

try:
    Case.model_validate_json('{"id":"cap-1","input":{},"graders":["exact",42]}')
except ValidationError as exc:
    print(exc.errors()[0]["loc"])  # ('graders', 1)
```

A case can name a grader before a project registers it. The registry checks availability at lookup time. Both components use the same name normalization function.

## Development checks

```sh
uv run ruff format --check
uv run ruff check
uv run mypy
uv run pytest -q
```

Mypy checks the package under `src/`. Ruff and pytest also cover the tests, which deliberately pass invalid values to exercise validation.
