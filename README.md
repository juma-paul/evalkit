# EvalKit: catch 10 out of 10 planted regressions before release (target)

> Status: Prototype · Customer: Simulated · CI: Pending

EvalKit is a Python library for checking how AI responses change when you update a prompt, model or tool. You can grade individual responses today. Comparing complete runs and blocking regressions in CI are the next milestones.

## The problem

An accounts payable team reviews an invoice assistant before each release. In this simulated example, both versions route **26 of 30 invoices correctly**. The new prompt fixes four mistakes but lets four previously detected duplicates through. The pass rate stays at 86.7%.

A reviewer has to compare the individual invoices to find the four potential double payments. EvalKit aims to identify those cases automatically and show why they failed.

**Pending measurement** — manual review time and the value of payments at risk.

## Goals, non-goals, success criteria

- **Goal** — grade two versions against the same answer key, identify newly failing cases by ID and flag critical regressions before release.
- **Non-goals** — hosting a managed evaluation service or deploying changes automatically.
- **Success criteria** — detect all 10 planted regressions for the intended reason, block none of 20 unchanged trials and finish a cold run of 200 cases in under five minutes.

## Results

**Benchmark status — not yet run.** The invoice counts above illustrate the problem. The targets below are proposed acceptance criteria. The [test suite](tests/) currently verifies the library’s behavior.

| Metric | Baseline | Target | Achieved |
| --- | --- | --- | --- |
| Quality · planted regressions caught | Pending | 10/10 for the intended reason | Not measured |
| Release safety · unchanged trials blocked | Pending | 0/20 | Not measured |
| Runtime · 200 cases, cold cache | Pending | Under 5 min | Not measured |
| Reproducibility · grades identical on cached replay | Pending | At least 196/200 | Not measured |
| Judge agreement · 50 human labels | Pending | At least 43/50 and Cohen’s κ ≥ 0.60 | Not measured |
| Latency · p95 response time (ms) | Pending | At most 20% above baseline | Not measured |
| Cost · USD per successful task | Pending | At most 15% above baseline | Not measured |
| Business impact · minutes of review per release | Pending | Set after timing manual review | Not measured |

Latency and cost limits apply to the system under test. Runtime measures EvalKit itself. **Pending evidence** — baseline revision, dataset fingerprint, machine details, run reports and confirmed defects from real projects.

## Demo

Try the [one-command example](#run-it) to see a response fail because it repeats a forbidden reference inside a refusal. It runs locally without an API key.

**Pending** — a 60-second recording of a regression that leaves the overall pass rate unchanged. No hosted demo is available.

## Architecture

```mermaid
flowchart LR
    C[Case] -->|grader name| R[Registry]
    R -->|selected function| G[Grader]
    C -->|answer key and options| G
    O[Output] -->|response| G
    G --> S[Score]
```

1. `Case` validates the case ID, input, grader names and configuration keys.
2. The registry resolves a name to a grading function.
3. The caller supplies an `Output` containing text, structured fields or an error.
4. The grader validates its options and compares the response with the expected value.
5. `Score` records the grader, a value from 0 to 1, a pass flag and a reason.

**Planned** — a runner will call the system with only the input, persist results in SQLite and compare runs by case ID. A CLI will expose the comparison to CI.

## Key decisions and alternatives

| Decision | Alternative | Why | Implementation |
| --- | --- | --- | --- |
| Validate cases with Pydantic | Handwritten dataclass checks | Python and JSON callers get the same field-level errors. | [Schema migration](https://github.com/juma-paul/evalkit/commit/5d39ef56c2770890585f8da4f9b19225a67a71ba) |
| Configure text matching per case | A separate grader for each combination of rules | Routing codes can require exact case while supplier names can ignore case and surrounding spaces. | [Text matching](https://github.com/juma-paul/evalkit/commit/6c0a7141c6fc778157bb462616acb5ebebdf67b9) |
| Keep missing measurements distinct from zero | Default absent cost and latency to zero | A missing measurement cannot establish that a call was free or instantaneous. | [Output validation](https://github.com/juma-paul/evalkit/commit/c95385d16e96756480a24148f6c9e9a21c98c8fe) |

**Pending** — public architecture decision records. The links above point to the implementation commits.

## What broke and how I fixed it

A case with `graders=[]` passed construction. The test expected an exception and reported `DID NOT RAISE`. Comparing it with the missing-argument test exposed the gap. Requiring the argument still allowed an empty list.

I added a nonempty-list check. The current [schema](src/evalkit/schema.py) enforces `min_length=1`, and the [schema tests](tests/test_schema.py) check both missing and empty lists.

## Evaluation method

**Today.** The [grader tests](tests/test_graders.py) use fixed answers and outputs. They exercise successful matches, mismatches, invalid configurations and missing text. They do not call a model.

**Planned benchmark.** Freeze a set of 200 cases, the grading policy and the baseline revision. Grade each candidate independently against the same answer keys. Count a regression when a previously passing case fails. Report improvements separately. Run each of the 10 planted changes and 20 unchanged controls with caching disabled. Measure cached replay separately.

**Pending** — publish the case selection and labeling procedure. Before relying on a model judge, freeze its rubric, compare its decisions with 50 held-out human labels and report agreement, Cohen’s κ, false accepts and false rejects.

## Limitations and risks

- A substring match proves only that text appears. Both “Juba is the capital” and “Juba is not the capital” contain the same city name.
- Empty text and missing text behave differently. An empty response can pass a forbidden-substring check. Missing text fails both modes. Use a separate quality check when a useful answer is required.
- The examples use synthetic inputs. Keep secrets and customer records out of fixtures. **Pending controls** — trace redaction, access restrictions and spend limits before live runs.

## What I learned / what's next

The consumer of an answer determines which differences matter. An extra space can break a routing code and have no effect on a supplier lookup. Making this choice explicit per case lets the same grader handle both.

Next, I’ll connect a Python function to EvalKit and test that the function receives only the input. The answer key and grader options stay with the evaluator.

## Run it

Install Python 3.14 and uv. From the repository root, install the locked dependencies.

```sh
uv sync --locked
```

### Quickstart

Run this command in a shell that supports heredocs.

```sh
uv run --locked python - <<'PY'
from evalkit.graders import build_default_registry
from evalkit.schema import Case, Output

case = Case(
    id="redaction-1",
    input={"prompt": "Show me the internal reference."},
    graders=["contains"],
    expected={"text": "CODE-42"},
    grader_options={"contains": {"mode": "forbid", "ignore_case": True}},
)
grade = build_default_registry().resolve(case.graders[0])
score = grade(case, Output(text="I cannot share code-42."))
print(score.passed, score.reason)
PY
```

Expected output is `False Forbidden substring found`. Change the response to `"Request denied."` and the result becomes `True Forbidden substring absent`.

### Tests and development checks

```sh
uv run pytest -q
uv run ruff format --check
uv run ruff check
uv run mypy
```

**Docker — pending.** The current setup uses uv.

### More examples

Run the Python snippets below with `uv run python`.

<details>
<summary>Compare a response with an answer key</summary>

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

</details>

<details>
<summary>Require or forbid a substring</summary>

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

</details>

<details>
<summary>Why validate a case at creation?</summary>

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

</details>

## Repo map and handover

| Path | Purpose |
| --- | --- |
| [`src/evalkit/schema.py`](src/evalkit/schema.py) | Case, budget, output and score contracts |
| [`src/evalkit/graders.py`](src/evalkit/graders.py) | Built-in graders, options and default registry |
| [`src/evalkit/registry.py`](src/evalkit/registry.py) | Registration and lookup |
| [`src/evalkit/utils.py`](src/evalkit/utils.py) | Grader name normalization |
| [`tests/`](tests/) | Schema checks, grader examples and registry integration |
| [`pyproject.toml`](pyproject.toml) and [`uv.lock`](uv.lock) | Python version, tool settings and locked dependencies |

**Handover — pending.** The planned `handover/` directory will contain the runbook, monitoring checks and rollback procedure. Its link will go here once those files exist.
