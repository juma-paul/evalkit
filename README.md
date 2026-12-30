# EvalKit: Find the regressions your pass rate hides

EvalKit is a Python library for grading individual AI responses against explicit rules. It returns a score, a verdict and a reason for each check.

> **Prototype** · Simulated customer · Python 3.14

## Why it exists

An accounts payable team tests two versions of an invoice assistant. Both route **26 of 30 invoices correctly (86.7%)**. The new prompt fixes four mistakes but approves four duplicates the old prompt caught. To find the four potential double payments, the reviewer has to look at which invoices changed.

## See it in action

Try a smaller version with two invoices. After [setup](#run-it), run this from the repository root in Bash or Zsh. No API key is needed.

```sh
uv run --locked python - <<'PY'
from evalkit.graders import build_default_registry
from evalkit.schema import Case, Output

grade = build_default_registry().resolve("text_match")
# Invoice   Expected  Before  After
rows = [
    ("INV-17", "HOLD", "HOLD", "PAY"),  # duplicate
    ("INV-18", "PAY", "HOLD", "PAY"),   # valid invoice
]

for ref, expected, before, after in rows:
    case = Case(
        id=ref,
        input={"invoice_id": ref},
        graders=["text_match"],
        expected={"text": expected},
    )
    scores = [grade(case, Output(text=answer)) for answer in (before, after)]
    print(ref, " -> ".join("PASS" if score.passed else "FAIL" for score in scores))
PY
```

```text
INV-17 PASS -> FAIL
INV-18 FAIL -> PASS
```

## Results

| Two-invoice example | Before | After |
| --- | ---: | ---: |
| Correct decisions | 1/2 | 1/2 |
| Duplicates approved for payment | 0/1 | 1/1 |

The example pairs four simulated responses by invoice ID. EvalKit grades each response against the same answer key for that invoice using strict text equality. **INV-17** is the regression.

Automated run comparison and CI gating are planned. Detection rates and false alarms on real runs remain unmeasured.

## How it works

```mermaid
flowchart LR
    C[Case] -->|grader name| R[Registry]
    R -->|function| G[Grader]
    C -->|answer key and options| G
    O[Output] -->|response| G
    G --> S[Score]
```

1. A [`Case`](src/evalkit/schema.py) holds the input, answer key and grading rules. The caller supplies the response as an `Output`.
2. The [registry](src/evalkit/registry.py) resolves the selected grader. [`text_match`](src/evalkit/graders.py) compares full strings. `contains` requires or forbids a substring.
3. Each grader returns a `Score` with a value from 0 to 1, a pass flag and a reason. A substring check can confirm a citation appears, but cannot tell whether it supports the answer.

## What broke and what I learned

My first `Case` accepted `graders=[]`. The argument was required, yet the evaluator had no rule to apply. I added `min_length=1` and [separate tests for missing and empty lists](tests/test_schema.py).

I learned to write a test for what the next component actually needs. That matters for text matching too. A router may require exactly `HOLD`, while a supplier lookup may accept `NILE SUPPLIES` and `Nile Supplies`. Matching is strict by default, with case folding and trimming [configurable per case](tests/test_graders.py).

## Run it

With Git, Python 3.14 and uv installed, clone the repository, install the locked dependencies and run the tests.

```sh
git clone https://github.com/juma-paul/evalkit.git
cd evalkit
uv sync --locked
uv run --locked pytest -q
```

Run the [invoice example](#see-it-in-action) from this directory.
