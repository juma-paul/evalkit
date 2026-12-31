"""Define evaluation records and load cases from JSON Lines datasets."""

from dataclasses import dataclass, field
from hashlib import file_digest
from math import inf
from pathlib import Path
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from evalkit.utils import normalize_grader_name

type GraderName = Annotated[str, AfterValidator(normalize_grader_name)]


class Budget(BaseModel):
    """Optional upper limits for one case. A missing limit is unconstrained."""

    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    max_latency_ms: float | None = Field(default=None, ge=0)
    max_cost_usd: float | None = Field(default=None, ge=0)


class Case(BaseModel):
    """Describe one scenario and keep grading instructions separate from system input.

    Validate the shape here. The runner checks the selected graders and their
    requirements against the registry before it makes the first system call.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    input: dict[str, object]
    graders: list[GraderName] = Field(min_length=1)
    grader_options: dict[str, dict[str, object]] = Field(default_factory=dict)
    expected: dict[str, object] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    rubric: str | None = None
    source: str | None = None
    notes: str = ""
    budget: Budget = Field(default_factory=Budget)

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("id cannot be blank")
        return value

    @field_validator("graders")
    @classmethod
    def validate_unique_graders(cls, names: list[str]) -> list[str]:
        if len(names) != len(set(names)):
            raise ValueError("duplicate grader names")
        return names

    @model_validator(mode="after")
    def validate_grader_options(self) -> Self:
        unused = self.grader_options.keys() - set(self.graders)
        if unused:
            raise ValueError(f"Options for unselected graders: {sorted(unused)}")
        return self


def fingerprint_dataset(path: str | Path) -> str:
    """Hash the exact file bytes so a changed dataset requires a new baseline."""
    with Path(path).open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def _parse_case_line(line: str, location: str) -> Case:
    """Attach the file and physical line number to Pydantic's per-record errors."""
    try:
        return Case.model_validate_json(line)
    except ValidationError as exc:
        if exc.errors()[0]["type"] == "json_invalid":
            raise ValueError(f"{location}: Invalid JSON") from exc
        raise ValueError(f"{location}: Invalid case: {exc}") from exc


def load_dataset(path: str | Path) -> list[Case]:
    """Load a nonempty JSONL dataset in file order, rejecting duplicate IDs."""
    cases: dict[str, Case] = {}
    with Path(path).open(encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            location = f"{path}, line {number}"
            case = _parse_case_line(line, location)
            if case.id in cases:
                raise ValueError(f"{location}: Duplicate case ID: {case.id}")
            cases[case.id] = case

    if not cases:
        raise ValueError(f"{path}: Dataset is empty")
    return list(cases.values())


@dataclass
class Output:
    """A response or an execution error, plus any measurements the call produced.

    A zero cost is a known value. None means the system supplied no cost.
    """

    text: str | None = None
    latency_ms: float | None = None
    tokens: int | None = None
    cost_usd: float | None = None
    error: str | None = None
    fields: dict[str, object] | None = None
    tool_calls: list[dict[str, object]] | None = None
    trace_id: str | None = None

    def __post_init__(self) -> None:
        has_response = self.text is not None or self.fields is not None
        has_error = self.error is not None

        if has_response == has_error:
            raise ValueError("Provide either a response or an error")

        if self.error is not None and not self.error.strip():
            raise ValueError("error cannot be blank")

        self._validate_measurements()

    def _validate_measurements(self) -> None:
        # Exact type checks keep True and False out of numeric measurements.
        measurements = {"latency_ms": self.latency_ms, "cost_usd": self.cost_usd}
        for name, value in measurements.items():
            if value is None:
                continue
            if type(value) not in (int, float) or not 0 <= value < inf:
                raise ValueError(f"{name} must be finite and nonnegative")

        tokens = self.tokens
        if tokens is not None and (type(tokens) is not int or tokens < 0):
            raise ValueError("tokens must be a nonnegative integer")


@dataclass
class Score:
    """A grader's value, decision and reason. Each grader defines its own pass rule."""

    grader: str
    value: float
    passed: bool
    reason: str

    def __post_init__(self) -> None:
        if type(self.value) not in (int, float) or not 0 <= self.value <= 1:
            raise ValueError("value must be between 0 and 1")

        self.grader = normalize_grader_name(self.grader)

        if not isinstance(self.passed, bool):
            raise TypeError("passed must be a boolean")

        if not isinstance(self.reason, str):
            raise TypeError("reason must be a string")

        if not self.reason.strip():
            raise ValueError("reason cannot be blank")


def _all_checks_passed(scores: list[Score]) -> bool | None:
    """Return None for unassessed checks, since Python's all([]) would pass."""
    return all(score.passed for score in scores) if scores else None


@dataclass
class Result:
    """Keep task correctness and operational limits separate for a single case."""

    case_id: str
    output: Output
    task_scores: list[Score] = field(default_factory=list)
    operational_scores: list[Score] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    @property
    def task_success(self) -> bool | None:
        return _all_checks_passed(self.task_scores)

    @property
    def operational_compliance(self) -> bool | None:
        return _all_checks_passed(self.operational_scores)

    @property
    def overall_passed(self) -> bool | None:
        """Fail system errors even when there are no scores to combine."""
        if self.output.error is not None:
            return False
        return _all_checks_passed(self.task_scores + self.operational_scores)


@dataclass
class Run:
    """Collect results by stable case ID for one dataset and grading policy."""

    run_id: str
    dataset_fingerprint: str
    policy_version: str
    results: dict[str, Result] = field(default_factory=dict)

    def add_result(self, result: Result) -> None:
        """Reject duplicates before they can overwrite evidence from another call."""
        if result.case_id in self.results:
            raise ValueError(f"Duplicate case ID: {result.case_id}")
        self.results[result.case_id] = result
