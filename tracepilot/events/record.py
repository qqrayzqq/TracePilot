from datetime import UTC, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class EventRecord(BaseModel):
    """One event at its actual timestamp, including seconds and fractions."""

    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, str_strip_whitespace=True
    )

    line_id: int = Field(gt=0)
    occurred_at: AwareDatetime
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)

    @field_validator("occurred_at")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)
