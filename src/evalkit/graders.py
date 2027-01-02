"""Grade text using the rules selected by each case."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from evalkit.registry import GraderRegistry
from evalkit.schema import Case, Output, Score


def _require_expected_text(case: Case, grader: str) -> str:
    if "text" not in case.expected:
        raise ValueError(f"{grader} requires expected.text")

    expected = case.expected["text"]
    if not isinstance(expected, str):
        raise TypeError("expected.text must be a string")

    return expected


class TextMatchOptions(BaseModel):
    """Match literally unless a case opts into trimming or case folding."""

    model_config = ConfigDict(strict=True, extra="forbid")

    ignore_case: bool = False
    strip_whitespace: bool = False

    def normalize(self, text: str) -> str:
        if self.strip_whitespace:
            text = text.strip()
        return text.casefold() if self.ignore_case else text


def _prepare_text_match(case: Case) -> tuple[TextMatchOptions, str]:
    options = TextMatchOptions.model_validate(case.grader_options.get("text_match", {}))
    expected = options.normalize(_require_expected_text(case, "text_match"))
    return options, expected


def text_match(case: Case, output: Output) -> Score:
    """Compare the entire response and answer key under the same normalization."""
    options, expected = _prepare_text_match(case)
    actual = output.text
    passed = actual is not None and options.normalize(actual) == expected

    return Score(
        grader="text_match",
        value=1.0 if passed else 0.0,
        passed=passed,
        reason="Text matched" if passed else "Text mismatch",
    )


class ContainsOptions(TextMatchOptions):
    mode: Literal["require", "forbid"] = "require"


def _prepare_contains(case: Case) -> tuple[ContainsOptions, str]:
    options = ContainsOptions.model_validate(case.grader_options.get("contains", {}))
    expected = options.normalize(_require_expected_text(case, "contains"))
    if not expected.strip():
        raise ValueError("contains requires nonblank expected.text")
    return options, expected


def contains(case: Case, output: Output) -> Score:
    """Check a required or forbidden substring without judging the claim around it."""
    options, expected = _prepare_contains(case)

    # Missing text cannot establish that a forbidden substring was absent.
    if output.text is None:
        return Score(
            grader="contains", value=0.0, passed=False, reason="No text to check"
        )

    found = expected in options.normalize(output.text)
    if options.mode == "forbid":
        passed = not found
        reason = "Forbidden substring found" if found else "Forbidden substring absent"
    else:
        passed = found
        reason = "Substring found" if found else "Substring missing"

    return Score(
        grader="contains",
        value=1.0 if passed else 0.0,
        passed=passed,
        reason=reason,
    )


def _latency_limit(case: Case) -> float:
    limit = case.budget.max_latency_ms
    if limit is None:
        raise ValueError("latency_budget requires budget.max_latency_ms")
    return limit


def _cost_limit(case: Case) -> float:
    limit = case.budget.max_cost_usd
    if limit is None:
        raise ValueError("cost_budget requires budget.max_cost_usd")
    return limit


def _budget_score(grader: str, actual: float | None, limit: float, unit: str) -> Score:
    if actual is None:
        return Score(grader, 0.0, False, "Missing measurement")

    passed = actual <= limit
    reason = f"Measured {actual} {unit}, limit {limit} {unit}"
    return Score(grader, float(passed), passed, reason)


def latency_budget(case: Case, output: Output) -> Score:
    return _budget_score(
        "latency_budget", output.latency_ms, _latency_limit(case), "ms"
    )


def cost_budget(case: Case, output: Output) -> Score:
    return _budget_score("cost_budget", output.cost_usd, _cost_limit(case), "USD")


def build_default_registry() -> GraderRegistry:
    """Build a fresh registry so custom registrations stay local to one caller."""
    registry = GraderRegistry()
    # Use the same option and answer-key checks during validation and grading.
    registry.register("text_match", text_match, validate=_prepare_text_match)
    registry.register("contains", contains, validate=_prepare_contains)

    registry.register(
        "latency_budget", latency_budget, validate=_latency_limit, operational=True
    )
    registry.register(
        "cost_budget", cost_budget, validate=_cost_limit, operational=True
    )
    return registry
