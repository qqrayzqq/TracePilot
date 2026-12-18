from datetime import datetime
from typing import Protocol


class TelemetryRepository(Protocol):
    def get_last_update(self, line_id: int) -> datetime | None:
        """Return the last update time, or None if the line has no telemetry.

        Raises:
            LineNotFoundError: If the line is unknown.
        """
        ...
