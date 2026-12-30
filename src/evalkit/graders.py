from typing import Literal

from pydantic import BaseModel, ConfigDict

from evalkit.registry import GraderRegistry
from evalkit.schema import Case, Output, Score


def _expected_text(case: Case, grader: str) -> str:
    if "text" not in case.expected:
        raise ValueError(f"{grader} requires expected.text")

    expected = case.expected["text"]
    if not isinstance(expected, str):
        raise TypeError("expected.text must be a string")

    return expected


class TextMatchOptions(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    ignore_case: bool = False
    strip_whitespace: bool = False

    def normalize(self, text: str) -> str:
        if self.strip_whitespace:
            text = text.strip()
        return text.casefold() if self.ignore_case else text


def _prepare_text_match(case: Case) -> tuple[TextMatchOptions, str]:
    options = TextMatchOptions.model_validate(case.grader_options.get("text_match", {}))
    expected = options.normalize(_expected_text(case, "text_match"))
    return options, expected


def text_match(case: Case, output: Output) -> Score:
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
    expected = options.normalize(_expected_text(case, "contains"))
    if not expected.strip():
        raise ValueError("contains requires nonblank expected.text")
    return options, expected


def contains(case: Case, output: Output) -> Score:
    options, expected = _prepare_contains(case)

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


def build_default_registry() -> GraderRegistry:
    registry = GraderRegistry()
    registry.register("text_match", text_match, validate=_prepare_text_match)
    registry.register("contains", contains, validate=_prepare_contains)
    return registry
