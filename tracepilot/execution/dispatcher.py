from tracepilot.exceptions import ToolExecutionError, UnknownToolError
from tracepilot.execution.registry import Tool, ToolResult


def execute_tool(tool_name: str, registry: dict[str, Tool]) -> ToolResult:
    """Run one registered tool and return its result unchanged.

    Args:
        tool_name: Exact name of the requested tool.
        registry: Tools prepared for the current investigation.

    Returns:
        The selected tool's result, including any error it reports.

    Raises:
        UnknownToolError: If the name is missing from the registry.
            No tool is called in this case.
        ToolExecutionError: If the selected tool raises an exception.
            The original exception is available as the cause.
    """
    tool = registry.get(tool_name)
    if tool is None:
        raise UnknownToolError(tool_name)

    try:
        return tool()
    except Exception as error:
        raise ToolExecutionError(tool_name) from error
