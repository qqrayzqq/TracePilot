from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, model_validator

from tracepilot.tool_status import ToolStatus


class TelemetryFreshnessResult(BaseModel):
    """Timestamp and elapsed time for one telemetry source, when available."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    line_id: int = Field(gt=0)
    status: ToolStatus
    last_updated_at: AwareDatetime | None = None
    age_seconds: int | None = Field(default=None, ge=0)
    error_message: str | None = None

    @computed_field
    @property
    def age_minutes(self) -> float | None:
        """Supply the conversion to the agent without rounding short delays."""
        return self.age_seconds / 60 if self.age_seconds is not None else None

    @model_validator(mode="after")
    def validate_consistency(self) -> Self:
        if self.status == ToolStatus.PARTIAL_DATA:
            raise ValueError("A single telemetry timestamp cannot have partial coverage")

        if self.status == ToolStatus.SUCCESS:
            if self.last_updated_at is None or self.age_seconds is None:
                raise ValueError("SUCCESS requires last_updated_at and age_seconds")
        elif self.last_updated_at is not None or self.age_seconds is not None:
            raise ValueError("Only SUCCESS can include last_updated_at or age_seconds")

        if self.status == ToolStatus.ERROR:
            if self.error_message is None or not self.error_message.strip():
                raise ValueError("ERROR requires a non-blank error_message")
        elif self.error_message is not None:
            raise ValueError("Only ERROR can include error_message")

        return self
