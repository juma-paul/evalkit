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


def text_match(case: Case, output: Output) -> Score:
    options = TextMatchOptions.model_validate(case.grader_options.get("text_match", {}))
    expected = options.normalize(_expected_text(case, "text_match"))
    actual = output.text
    passed = actual is not None and options.normalize(actual) == expected

    return Score(
        grader="text_match",
        value=1.0 if passed else 0.0,
        passed=passed,
        reason="Text matched" if passed else "Text mismatch",
    )


def build_default_registry() -> GraderRegistry:
    registry = GraderRegistry()
    registry.register("text_match", text_match)
    return registry
