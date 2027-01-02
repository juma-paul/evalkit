"""Resolve grader names and check their requirements before execution."""

from collections.abc import Callable
from dataclasses import dataclass

from evalkit.schema import Case, Output, Score
from evalkit.utils import normalize_grader_name

type Grader = Callable[[Case, Output], Score]
type CaseValidator = Callable[[Case], object]


@dataclass(frozen=True)
class _Registration:
    grade: Grader
    validate: CaseValidator | None
    operational: bool


class GraderRegistry:
    """Keep each grader and its optional case validator under one normalized name."""

    def __init__(self) -> None:
        self._registrations: dict[str, _Registration] = {}

    def register(
        self,
        name: str,
        grader: Grader,
        *,
        validate: CaseValidator | None = None,
        operational: bool = False,
    ) -> None:
        """Register once so a later plugin cannot silently change the grading rules."""
        key = normalize_grader_name(name)
        if key in self._registrations:
            raise ValueError(f"{key} is already registered")
        if not callable(grader):
            raise TypeError("grader must be callable")
        if validate is not None and not callable(validate):
            raise TypeError("validate must be callable")

        self._registrations[key] = _Registration(grader, validate, operational)

    def _lookup(self, name: str) -> _Registration:
        key = normalize_grader_name(name)
        if key not in self._registrations:
            raise KeyError(f"Unknown grader: {key}")
        return self._registrations[key]

    def resolve(self, name: str) -> Grader:
        """Return the callable for a registered grader or raise KeyError."""
        return self._lookup(name).grade

    def is_operational(self, name: str) -> bool:
        return self._lookup(name).operational

    def validate_case(self, case: Case) -> None:
        """Check availability and grader-specific requirements without scoring."""
        for name in case.graders:
            validate = self._lookup(name).validate
            if validate is not None:
                validate(case)
