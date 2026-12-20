from pydantic import BaseModel, ConfigDict, Field


class InvestigationDraft(BaseModel):
    """Collect investigation parameters across messages. Unknown values stay None."""

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        validate_assignment=True,
    )

    line_id: int | None = Field(
        default=None,
        ge=1,
        description="Identifier of the production line to investigate.",
    )
    period_hours: int | None = Field(
        default=None,
        gt=0,
        description="Length of the investigation window in whole hours.",
    )
    baseline_units_per_hour: int | None = Field(
        default=None,
        gt=0,
        description="Usual production rate in units per hour.",
    )
    dashboard_units_per_hour: int | None = Field(
        default=None,
        ge=0,
        description="Dashboard reading in units per hour, including zero.",
    )

    @property
    def missing_fields(self) -> list[str]:
        """List unanswered fields in declaration order, treating zero as known."""
        return [name for name, value in self.model_dump().items() if value is None]

    @property
    def is_complete(self) -> bool:
        """Whether the draft is ready to become an investigation."""
        return not self.missing_fields
