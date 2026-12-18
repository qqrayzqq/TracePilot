from datetime import UTC, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class ProductionRecord(BaseModel):
    """Production count for one minute on a single line.

    Attributes:
        line_id: Identifier of the production line.
        period_start: Start of the minute, stored in UTC.
        produced_units: Units produced during that minute, including zero.
    """

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    line_id: int = Field(gt=0)
    period_start: AwareDatetime
    produced_units: int = Field(ge=0)

    @field_validator("period_start", mode="after")
    @classmethod
    def validate_period_start(cls, value: datetime) -> datetime:
        start_utc = value.astimezone(UTC)
        if start_utc.second != 0 or start_utc.microsecond != 0:
            raise ValueError("period_start must be aligned to a full minute in UTC")
        return start_utc
