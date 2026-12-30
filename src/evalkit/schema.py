from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from evalkit.utils import normalize_grader_name

type GraderName = Annotated[str, AfterValidator(normalize_grader_name)]


class Case(BaseModel):
    """One evaluation scenario. The runner resolves grader names before execution."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    input: dict[str, object]
    graders: list[GraderName] = Field(min_length=1)
    expected: dict[str, object] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)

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
