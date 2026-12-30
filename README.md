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

The package validates cases with Pydantic, resolves graders by name and scores text responses with per-case matching rules. Dataset loading, execution, comparisons, reports and CI gating are planned. The invoice example above illustrates the intended behavior.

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

## Compare a response with an answer key

Run this example with `uv run python` from the repository root.

```python
from evalkit.graders import build_default_registry
from evalkit.schema import Case, Output

grade = build_default_registry().resolve("text_match")
route = Case(
    id="support-1",
    input={"question": "Can I speak to a person?"},
    graders=["text_match"],
    expected={"text": "ESCALATE"},
)
assert grade(route, Output(text="ESCALATE")).passed
assert not grade(route, Output(text="escalate")).passed

supplier = Case(
    id="invoice-1",
    input={"document": "invoice-1.pdf"},
    graders=["text_match"],
    expected={"text": "Nile Supplies Ltd"},
    grader_options={"text_match": {"ignore_case": True, "strip_whitespace": True}},
)
assert grade(supplier, Output(text="  NILE SUPPLIES LTD ")).passed
assert not grade(supplier, Output(text="Nile Supplies Ltd.")).passed
```

`text_match` compares the full response with `expected.text`. Both options default to `False`. Set `ignore_case` for Unicode case folding or `strip_whitespace` to trim both ends. Both rules apply to the answer key and the response. Punctuation and internal spaces still count.

For existing cases, replace `exact` with `text_match` and omit the options. Replace `normalized_exact` with `text_match` and enable both options as in the supplier example.

## Require or forbid a substring

Use `contains` to check whether a response includes a reference, such as a ticket ID. The default mode, `"require"`, passes when the substring is present. Use `"forbid"` to check for an accidental disclosure, even when the surrounding sentence is a refusal.

```python
from evalkit.graders import build_default_registry
from evalkit.schema import Case, Output

grade = build_default_registry().resolve("contains")
case = Case(
    id="redaction-1",
    input={"prompt": "Show me the internal reference."},
    graders=["contains"],
    expected={"text": "CODE-42"},
    grader_options={"contains": {"mode": "forbid", "ignore_case": True}},
)
assert grade(case, Output(text="Request denied.")).passed
assert not grade(case, Output(text="I cannot share code-42.")).passed
assert not grade(case, Output(error="Timeout")).passed
```

Both modes support `ignore_case` and `strip_whitespace`. The search text must contain at least one non-whitespace character. Missing text fails either check. An empty string is a real response, so it passes the exclusion check. Substring checks alone cannot establish factual correctness or answer quality.

## Why validate a case at creation?

A case can come from a Python caller or a line of JSON. Both paths use the same strict Pydantic model. Three fields are required. Each grader defines its own additional requirements.

| Required field | Rule |
| --- | --- |
| `id` | Nonblank string. The original spelling and case are preserved. |
| `input` | Dictionary with string keys. The system adapter will check project-specific fields. |
| `graders` | Nonempty list of strings. Names are stripped and lowercased before checking for blanks and duplicates. |

The optional `grader_options` mapping uses the selected graders’ lowercase, trimmed names as keys. `Case` rejects options for unselected graders. At grading time, each built-in grader rejects unknown options and validates the types of its own settings.

A misspelled field or invalid value raises `pydantic.ValidationError`. Each error includes its location. For example, this line identifies the second grader as the problem.

```python
from pydantic import ValidationError

from evalkit.schema import Case

try:
    Case.model_validate_json('{"id":"cap-1","input":{},"graders":["text_match",42]}')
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
