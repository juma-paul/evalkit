from collections.abc import Callable
from time import perf_counter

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

    error = None
    start = perf_counter()
    try:
        text = system(case.input)
    except Exception as exc:  # noqa: BLE001 - Isolate each system call
        text = None
        error = type(exc).__name__

    latency_ms = (perf_counter() - start) * 1_000

    if error is None and not isinstance(text, str):
        raise TypeError("system must return a string")

    return Output(text=text, error=error, latency_ms=latency_ms)
