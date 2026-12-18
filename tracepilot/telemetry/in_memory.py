from datetime import datetime

from tracepilot.exceptions import LineNotFoundError


class InMemoryTelemetryRepository:
    """Store an independent snapshot of the last update for each line."""

    def __init__(self, lines: dict[int, datetime | None]) -> None:
        self._lines = lines.copy()

    def get_last_update(self, line_id: int) -> datetime | None:
        if line_id not in self._lines:
            raise LineNotFoundError(line_id)
        return self._lines[line_id]
