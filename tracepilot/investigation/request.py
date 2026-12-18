from pydantic import BaseModel, ConfigDict, Field


class InvestigationRequest(BaseModel):
    """Validate all four parameters supplied together in a structured request."""

    model_config = ConfigDict(strict=True, extra="forbid")

    line_id: int = Field(ge=1)
    period_hours: int = Field(gt=0)
    baseline_units_per_hour: int = Field(gt=0)
    dashboard_units_per_hour: int = Field(ge=0)
