from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from evalkit.utils import normalize_grader_name

type GraderName = Annotated[str, AfterValidator(normalize_grader_name)]


class Budget(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    max_latency_ms: float | None = Field(default=None, ge=0)
    max_cost_usd: float | None = Field(default=None, ge=0)


class Case(BaseModel):
    """One evaluation scenario. The runner resolves grader names before execution."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    input: dict[str, object]
    graders: list[GraderName] = Field(min_length=1)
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
