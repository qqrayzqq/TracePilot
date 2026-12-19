import logging
from datetime import UTC, datetime

from tracepilot.exceptions import ToolCallLimitExceededError, ToolExecutionError
from tracepilot.execution.context import AgentContext
from tracepilot.execution.dispatcher import execute_tool
from tracepilot.execution.record import ToolCallRecord

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Run diagnostic tools sequentially against one investigation's budget."""

    def __init__(self, agent_context: AgentContext) -> None:
        self.agent_context = agent_context

    def execute(self, tool_name: str) -> ToolCallRecord:
        """Run one tool and append its outcome to the investigation history.

        Args:
            tool_name: Registered name of the requested diagnostic tool.

        Returns:
            The record added to history. A returned result is preserved even
            when its status is ERROR. An exception during execution produces
            a record with execution_error instead. Both consume one call.

        Raises:
            ToolCallLimitExceededError: The investigation has no calls left.
            UnknownToolError: The name is missing from the registry.
                Neither rejection starts a call or changes the history.
        """
        context = self.agent_context
        if context.calls_remaining <= 0:
            raise ToolCallLimitExceededError(context.max_calls)

        call_number = context.calls_used + 1
        called_at = datetime.now(UTC)
        try:
            result = execute_tool(tool_name, context.registry)
            execution_error = None
        except ToolExecutionError as error:
            logger.error("Сбой инструмента %s при проверке №%d", tool_name, call_number)
            result = None
            execution_error = str(error)

        record = ToolCallRecord(
            call_number=call_number,
            tool_name=tool_name,
            called_at=called_at,
            result=result,
            execution_error=execution_error,
        )
        context.tool_call_history.append(record)
        return record
