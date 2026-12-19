from typing import Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    model_validator,
)

from tracepilot.events.record import EventRecord
from tracepilot.tool_status import ToolStatus


class EventLogsResult(BaseModel):
    """An empty event list records a successful read. None indicates a read failure."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    line_id: int = Field(gt=0)
    start_time: AwareDatetime
    end_time: AwareDatetime
    events: tuple[EventRecord, ...] | None = None
    error_message: str | None = None

    @model_validator(mode="after")
    def validate_consistency(self) -> Self:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        if self.events is None:
            if not self.error_message or not self.error_message.strip():
                raise ValueError("A failed read requires an error message")
            return self
        if self.error_message is not None:
            raise ValueError("A successful read cannot include an error")
        for event in self.events:
            if event.line_id != self.line_id:
                raise ValueError("Event belongs to another line")
            if not self.start_time <= event.occurred_at < self.end_time:
                raise ValueError("Event is outside the requested interval")
        return self

    @computed_field
    @property
    def status(self) -> ToolStatus:
        if self.events is None:
            return ToolStatus.ERROR
        return ToolStatus.SUCCESS if self.events else ToolStatus.NO_DATA
