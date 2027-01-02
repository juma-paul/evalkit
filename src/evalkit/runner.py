"""Validate a complete batch, execute its cases and attach scores to each output."""

from evalkit.graders import build_default_registry
from evalkit.registry import GraderRegistry
from evalkit.schema import Case, Output, Result, Run
from evalkit.sut import System, run_sut, validate_input


def validate_cases(
    cases: list[Case], registry: GraderRegistry, *, required_text: str = "prompt"
) -> None:
    """Reject the entire batch before any paid call if even one case is invalid."""
    if not cases:
        raise ValueError("Cannot run an empty batch")

    seen_ids: set[str] = set()
    for case in cases:
        if case.id in seen_ids:
            raise ValueError(f"Duplicate case ID: {case.id}")
        seen_ids.add(case.id)

        try:
            validate_input(case, required_text=required_text)
            registry.validate_case(case)
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Case {case.id}: {exc}") from exc


def run_batch(
    cases: list[Case],
    system: System,
    *,
    required_text: str = "prompt",
    registry: GraderRegistry | None = None,
) -> dict[str, Output]:
    """Run each validated case once and index the ungraded outputs by case ID."""
    if registry is None:
        registry = build_default_registry()

    validate_cases(cases, registry, required_text=required_text)
    return {
        case.id: run_sut(case, system, required_text=required_text) for case in cases
    }


def _grade_case(case: Case, output: Output, registry: GraderRegistry) -> Result:
    """Apply the selected task graders in order and keep the case's original tags."""
    result = Result(case_id=case.id, output=output, tags=case.tags.copy())
    for name in case.graders:
        grade = registry.resolve(name)
        score = grade(case, output)

        if registry.is_operational(name):
            result.operational_scores.append(score)
        else:
            result.task_scores.append(score)
    return result


def evaluate(
    cases: list[Case],
    system: System,
    *,
    run_id: str,
    dataset_fingerprint: str,
    policy_version: str,
    required_text: str = "prompt",
    registry: GraderRegistry | None = None,
) -> Run:
    """Return an in-memory run using the same registry for validation and grading."""
    if registry is None:
        registry = build_default_registry()

    outputs = run_batch(cases, system, required_text=required_text, registry=registry)
    run = Run(run_id, dataset_fingerprint, policy_version)
    for case in cases:
        run.add_result(_grade_case(case, outputs[case.id], registry))

    return run
