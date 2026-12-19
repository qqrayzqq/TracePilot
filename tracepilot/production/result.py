from datetime import UTC, datetime, timedelta
from typing import Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from tracepilot.tool_status import ToolStatus


class ProductionCounterResult(BaseModel):
    """Production observed in the complete minutes of [start_time, end_time).

    A successful read reports the number of records, even when it is zero.
    A failed read reports an error instead. Missing minutes have no unit count.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    line_id: int = Field(gt=0)
    start_time: AwareDatetime
    end_time: AwareDatetime
    received_records: int | None = Field(default=None, ge=0)
    observed_units: int | None = Field(default=None, ge=0)
    error_message: str | None = None

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_boundary(cls, value: datetime) -> datetime:
        boundary = value.astimezone(UTC)
        if boundary.second or boundary.microsecond:
            raise ValueError("Interval boundaries must be aligned to whole minutes")
        return boundary

    @model_validator(mode="after")
    def validate_consistency(self) -> Self:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")

        if self.error_message is not None:
            if not self.error_message.strip():
                raise ValueError("error_message cannot be blank")
            if self.received_records is not None or self.observed_units is not None:
                raise ValueError("A failed read cannot include counts")
            return self

        if self.received_records is None:
            raise ValueError("A successful read requires received_records")
        if self.received_records > self.expected_records:
            raise ValueError("Received more records than minutes in the interval")
        if self.received_records == 0 and self.observed_units is not None:
            raise ValueError("Production is unknown when no records were received")
        if self.received_records > 0 and self.observed_units is None:
            raise ValueError("Received records require observed_units")
        return self

    @computed_field
    @property
    def expected_records(self) -> int:
        return (self.end_time - self.start_time) // timedelta(minutes=1)

    @computed_field
    @property
    def status(self) -> ToolStatus:
        if self.error_message is not None:
            return ToolStatus.ERROR
        if self.received_records == 0:
            return ToolStatus.NO_DATA
        if self.received_records == self.expected_records:
            return ToolStatus.SUCCESS
        return ToolStatus.PARTIAL_DATA

    @computed_field
    @property
    def coverage_percent(self) -> float | None:
        if self.received_records is None:
            return None
        return self.received_records * 100 / self.expected_records

    @property
    def coverage_label(self) -> str:
        """Show coverage without rounding a partial interval to an endpoint."""
        percent = self.coverage_percent
        if percent is None:
            return "неизвестно"
        if self.status == ToolStatus.PARTIAL_DATA:
            if round(percent, 1) == 100:
                return "<100%"
            if round(percent, 1) == 0:
                return "<0,1%"
        return f"{percent:.1f}%".replace(".", ",")

    @computed_field
    @property
    def observed_units_per_hour(self) -> float | None:
        """Average only over minutes with observations, including recorded zeros."""
        if not self.received_records or self.observed_units is None:
            return None
        return self.observed_units * 60 / self.received_records
