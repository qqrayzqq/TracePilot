from tracepilot.execution.record import ToolCallRecord
from tracepilot.execution.registry import Tool
from tracepilot.investigation.model import Investigation

DEFAULT_MAX_CALLS = 5


class AgentContext:
    """Hold the tool registry, shared budget and execution history for one case."""

    def __init__(
        self,
        investigation: Investigation,
        registry: dict[str, Tool],
        max_calls: int = DEFAULT_MAX_CALLS,
    ) -> None:
        self.investigation = investigation
        self.registry = registry
        self.max_calls = max_calls
        self.tool_call_history: list[ToolCallRecord] = []

    @property
    def calls_used(self) -> int:
        """Count started checks, including failures but excluding refusals."""
        return len(self.tool_call_history)

    @property
    def calls_remaining(self) -> int:
        """Return the number of checks still available across all tools."""
        return self.max_calls - self.calls_used
