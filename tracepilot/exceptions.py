from datetime import datetime


class LineNotFoundError(Exception):
    """The repository does not recognize the requested production line."""

    def __init__(self, line_id: int) -> None:
        self.line_id = line_id
        super().__init__(f"Production line {line_id} was not found")


class DuplicateProductionRecordError(ValueError):
    """Two production records refer to the same line and minute."""

    def __init__(self, line_id: int, period_start: datetime) -> None:
        self.line_id = line_id
        self.period_start = period_start
        super().__init__(
            f"Duplicate record for production line {line_id} at {period_start.isoformat()}"
        )


class UnknownToolError(Exception):
    """The requested tool is absent from the current investigation's registry.

    Attributes:
        tool_name: The name that the dispatcher could not resolve.
    """

    def __init__(self, tool_name: str) -> None:
        self.tool_name = tool_name
        super().__init__(f"Unknown tool {tool_name}")


class ToolCallLimitExceededError(Exception):
    """The investigation has used its diagnostic call budget."""

    def __init__(self, max_calls: int) -> None:
        self.max_calls = max_calls
        super().__init__(f"Diagnostic call limit reached ({max_calls})")


class ToolExecutionError(Exception):
    """A registered tool raised an exception before returning a result."""

    def __init__(self, tool_name: str) -> None:
        self.tool_name = tool_name
        super().__init__(f"Tool {tool_name} failed during execution")
