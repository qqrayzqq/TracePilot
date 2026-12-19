from datetime import datetime

from tracepilot.events.repository import EventRepository
from tracepilot.events.result import EventLogsResult
from tracepilot.exceptions import LineNotFoundError
from tracepilot.investigation.window import completed_minute_window


def get_event_logs(
    line_id: int,
    period_hours: int,
    current_time: datetime,
    repository: EventRepository,
) -> EventLogsResult:
    """Read line events in the same interval as the independent counter.

    Args:
        line_id: Production line from the validated investigation.
        period_hours: Number of hours to inspect.
        current_time: Timezone-aware reference time shared by the tools.
        repository: Read-only event source.

    Returns:
        Chronological observations, an empty log, or a read error.
        A warning alone does not establish a cause of reduced production.

    Raises:
        ValueError: If the reference time is naive or the period is not positive.
    """
    start, end = completed_minute_window(current_time, period_hours)
    try:
        events = repository.get_events(line_id, start, end)
    except LineNotFoundError as error:
        message = str(error)
    except TimeoutError:
        message = "Event log timed out"
    except ConnectionError:
        message = "Could not connect to the event log"
    else:
        return EventLogsResult(
            line_id=line_id, start_time=start, end_time=end, events=tuple(events)
        )

    return EventLogsResult(
        line_id=line_id, start_time=start, end_time=end, error_message=message
    )
