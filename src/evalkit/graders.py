from evalkit.registry import GraderRegistry
from evalkit.schema import Case, Output, Score


def exact(case: Case, output: Output) -> Score:
    if "text" not in case.expected:
        raise ValueError("exact requires expected.text")

    expected = case.expected["text"]
    if not isinstance(expected, str):
        raise TypeError("expected.text must be a string")

    passed = output.text == expected
    return Score(
        grader="exact",
        value=1.0 if passed else 0.0,
        passed=passed,
        reason="Exact match" if passed else "Text mismatch",
    )


def build_default_registry() -> GraderRegistry:
    registry = GraderRegistry()
    registry.register("exact", exact)
    return registry
