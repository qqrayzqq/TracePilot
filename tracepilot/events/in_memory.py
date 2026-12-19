from datetime import UTC, datetime

from tracepilot.events.record import EventRecord
from tracepilot.exceptions import LineNotFoundError


class InMemoryEventRepository:
    """Store a small chronological log for each known line."""

    def __init__(self, events: dict[int, list[EventRecord]]) -> None:
        self._events: dict[int, list[EventRecord]] = {}
        for line_id, entries in events.items():
            if any(event.line_id != line_id for event in entries):
                raise ValueError(f"Event log for line {line_id} contains another line")
            self._events[line_id] = sorted(entries, key=lambda event: event.occurred_at)

    def get_events(
        self, line_id: int, start_time: datetime, end_time: datetime
    ) -> list[EventRecord]:
        """Return all matching events, including events with identical timestamps."""
        if line_id not in self._events:
            raise LineNotFoundError(line_id)
        if start_time.utcoffset() is None or end_time.utcoffset() is None:
            raise ValueError("Both interval boundaries must include a time zone")

        start = start_time.astimezone(UTC)
        end = end_time.astimezone(UTC)
        if end < start:
            raise ValueError("end_time must not precede start_time")
        return [
            event
            for event in self._events[line_id]
            if start <= event.occurred_at < end
        ]
