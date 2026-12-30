from collections.abc import Callable

from evalkit.graders import build_default_registry
from evalkit.registry import GraderRegistry
from evalkit.schema import Case, Output, Result, Run
from evalkit.sut import run_sut, validate_input


def validate_cases(
    cases: list[Case], registry: GraderRegistry, *, required_text: str = "prompt"
) -> None:
    if not cases:
        raise ValueError("Cannot run an empty batch")

    seen: set[str] = set()
    for case in cases:
        if case.id in seen:
            raise ValueError(f"Duplicate case ID: {case.id}")
        seen.add(case.id)

        try:
            validate_input(case, required_text=required_text)
            registry.validate_case(case)
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Case {case.id}: {exc}") from exc


def run_batch(
    cases: list[Case],
    system: Callable[[dict[str, object]], str],
    *,
    required_text: str = "prompt",
    registry: GraderRegistry | None = None,
) -> dict[str, Output]:
    if registry is None:
        registry = build_default_registry()

    validate_cases(cases, registry, required_text=required_text)
    outputs = {}
    for case in cases:
        outputs[case.id] = run_sut(case, system, required_text=required_text)
    return outputs


def evaluate(
    cases: list[Case],
    system: Callable[[dict[str, object]], str],
    *,
    run_id: str,
    dataset_fingerprint: str,
    policy_version: str,
    required_text: str = "prompt",
    registry: GraderRegistry | None = None,
) -> Run:
    if registry is None:
        registry = build_default_registry()

    outputs = run_batch(cases, system, required_text=required_text, registry=registry)
    run = Run(run_id, dataset_fingerprint, policy_version)

    for case in cases:
        result = Result(case_id=case.id, output=outputs[case.id], tags=case.tags.copy())
        for name in case.graders:
            grader = registry.resolve(name)
            result.task_scores.append(grader(case, result.output))

        run.add_result(result)

    return run
