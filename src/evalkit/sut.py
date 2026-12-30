from collections.abc import Callable
from dataclasses import replace
from time import perf_counter

from evalkit.schema import Case, Output

type System = Callable[[dict[str, object]], str | Output]


def validate_input(case: Case, *, required_text: str = "prompt") -> None:
    value = case.input.get(required_text)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{required_text} must be a nonblank string")


def run_sut(
    case: Case,
    system: System,
    *,
    required_text: str = "prompt",
) -> Output:
    validate_input(case, required_text=required_text)

    start = perf_counter()
    try:
        response = system(case.input)
    except Exception as exc:  # noqa: BLE001 - Isolate each system call
        response = Output(error=type(exc).__name__)

    latency_ms = (perf_counter() - start) * 1_000

    if isinstance(response, str):
        return Output(text=response, latency_ms=latency_ms)

    if isinstance(response, Output):
        return replace(response, latency_ms=latency_ms)

    raise TypeError("system must return str or Output")
