from collections.abc import Callable
from datetime import datetime

from tracepilot.events.repository import EventRepository
from tracepilot.events.result import EventLogsResult
from tracepilot.events.tools import get_event_logs
from tracepilot.investigation.model import Investigation
from tracepilot.production.repository import ProductionRepository
from tracepilot.production.result import ProductionCounterResult
from tracepilot.production.tools import get_production_counter
from tracepilot.telemetry.repository import TelemetryRepository
from tracepilot.telemetry.result import TelemetryFreshnessResult
from tracepilot.telemetry.tools import get_telemetry_freshness

type ToolResult = (
    TelemetryFreshnessResult
    | ProductionCounterResult
    | EventLogsResult
)

type Tool = Callable[[], ToolResult]


def build_tool_registry(
    investigation: Investigation,
    current_time: datetime,
    telemetry_repository: TelemetryRepository,
    production_repository: ProductionRepository,
    event_repository: EventRepository,
) -> dict[str, Tool]:
    """Prepare diagnostic tools for one investigation without running them.

    Args:
        investigation: Line and time period read when each tool is called.
        current_time: Timezone-aware reference time shared by all tools.
        telemetry_repository: Source of the latest telemetry timestamp.
        production_repository: Source of per-minute production counts.
        event_repository: Source of production line events.

    Returns:
        A mapping from tool names to functions that take no arguments.
    """
    return {
        "get_production_counter": lambda: get_production_counter(
            line_id=investigation.line_id,
            period_hours=investigation.period_hours,
            current_time=current_time,
            repository=production_repository,
        ),
        "get_telemetry_freshness": lambda: get_telemetry_freshness(
            line_id=investigation.line_id,
            current_time=current_time,
            repository=telemetry_repository,
        ),
        "get_event_logs": lambda: get_event_logs(
            line_id=investigation.line_id,
            period_hours=investigation.period_hours,
            current_time=current_time,
            repository=event_repository,
        ),
    }
