# EvalKit

EvalKit is a Python library and command-line tool in development for teams that need to decide whether a prompt or model change is safe to ship.

## Why compare individual cases?

Imagine an invoice assistant that routes 26 of 30 invoices correctly. A new prompt fixes four mistakes but lets four duplicate invoices through. Accuracy stays at 86.7%. The accounting team now has four potential double payments to investigate.

EvalKit's goal is to catch that change before deployment, show exactly which invoices regressed, and explain why the release was blocked.

## How it will work

1. **Define the evaluation.** Give each case a stable ID, the input the system will see, and the graders that decide whether it succeeded. Keep expected answers separate from the input.
2. **Run both versions.** Replay the same versioned dataset against a baseline and a candidate. Save outputs, timings, costs and grading decisions in SQLite.
3. **Compare by case ID.** Report newly failing cases alongside improvements. Track task success, p95 latency and cost per successful task separately.
4. **Make a release decision.** Fail the CI check if a critical case regresses or an agreed threshold is exceeded. Link each failure to a redacted trace so a developer can reproduce it.

## What works today

The package validates individual cases with Pydantic and resolves grading functions by name. Dataset loading, execution, comparisons, reports and CI gating are planned. The invoice example above illustrates the intended behavior.

## Release targets

These are acceptance criteria for the finished harness. They have yet to be measured.

| Question | Target |
| --- | --- |
| Can it detect known regressions? | Catch all 10 planted faults for the expected reason. |
| Does it block unchanged systems? | Zero false blocks across 20 unchanged trials. |
| Can a developer run it during a review? | Complete a cold run of 200 cases in under 5 minutes. |
| Are cached grades reproducible? | Reproduce at least 196 of 200 grades on replay. |
| Can the model judge be trusted on the labeled set? | Match at least 43 of 50 independent human verdicts with Cohen’s κ of at least 0.60. |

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
