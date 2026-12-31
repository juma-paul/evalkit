"""Adapt a system call to one measured Output per case."""

from collections.abc import Callable
from dataclasses import replace
from time import perf_counter

from evalkit.schema import Case, Output

type System = Callable[[dict[str, object]], str | Output]


def validate_input(case: Case, *, required_text: str = "prompt") -> None:
    """Require a nonblank string under the key expected by this system."""
    value = case.input.get(required_text)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{required_text} must be a nonblank string")


def run_sut(
    case: Case,
    system: System,
    *,
    required_text: str = "prompt",
) -> Output:
    """Time the system call and retain failures so they count in the run.

    Only the input payload reaches the system. Invalid inputs and unsupported
    return types raise immediately because they are integration errors.
    """
    validate_input(case, required_text=required_text)

    start = perf_counter()
    try:
        response = system(case.input)
    except Exception as exc:  # noqa: BLE001 - Isolate each system call
        # Exception messages can include private inputs. Record only the type.
        response = Output(error=type(exc).__name__)

    latency_ms = (perf_counter() - start) * 1_000

    if isinstance(response, str):
        return Output(text=response, latency_ms=latency_ms)

    if isinstance(response, Output):
        # Keep reported usage while measuring the full call on EvalKit's clock.
        return replace(response, latency_ms=latency_ms)

    raise TypeError("system must return str or Output")
