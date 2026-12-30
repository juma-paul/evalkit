from collections.abc import Callable

from evalkit.schema import Case, Output


def validate_input(case: Case, *, required_text: str = "prompt") -> None:
    value = case.input.get(required_text)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{required_text} must be a nonblank string")


def run_sut(
    case: Case,
    system: Callable[[dict[str, object]], str],
    *,
    required_text: str = "prompt",
) -> Output:
    validate_input(case, required_text=required_text)

    text = system(case.input)
    if not isinstance(text, str):
        raise TypeError("system must return a string")

    return Output(text=text)
