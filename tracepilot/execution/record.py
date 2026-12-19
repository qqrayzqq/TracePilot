from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from tracepilot.execution.registry import ToolResult


class ToolCallRecord(BaseModel):
    """Record the outcome of one started diagnostic call.

    Attributes:
        call_number: One-based position in this investigation's history.
        tool_name: Registered name of the tool that was called.
        called_at: Time when execution started, including the time zone.
        result: Returned observation, including a tool-reported error.
        execution_error: Failure description when the tool returned no result.
    """

    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, str_strip_whitespace=True
    )

    call_number: int = Field(gt=0)
    tool_name: str = Field(min_length=1)
    called_at: AwareDatetime
    result: ToolResult | None = None
    execution_error: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_outcome(self) -> Self:
        has_result = self.result is not None
        has_execution_error = self.execution_error is not None

        if has_result == has_execution_error:
            raise ValueError("Provide exactly one of result or execution_error")
        return self
