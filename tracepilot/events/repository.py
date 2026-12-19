from datetime import datetime
from typing import Protocol

from tracepilot.events.record import EventRecord


class EventRepository(Protocol):
    """Read events without changing the state of the production line."""

    def get_events(
        self, line_id: int, start_time: datetime, end_time: datetime
    ) -> list[EventRecord]:
        """Return events in [start_time, end_time), oldest first.

        An empty list means the read succeeded with no matching events.

        Raises:
            LineNotFoundError: If the line is unknown.
            TimeoutError: If the source did not respond in time.
            ConnectionError: If the source could not be reached.
        """
        ...
