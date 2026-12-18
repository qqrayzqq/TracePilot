from datetime import datetime
from typing import Protocol

from tracepilot.production.record import ProductionRecord


class ProductionRepository(Protocol):
    """Provide access to per-minute production counts."""

    def get_production_records(
        self,
        line_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> list[ProductionRecord]:
        """Return records whose period_start falls in [start_time, end_time).

        Args:
            line_id: Identifier of the production line.
            start_time: Inclusive, timezone-aware start of the interval.
            end_time: Exclusive, timezone-aware end of the interval.

        Returns:
            Records ordered by period_start, oldest first, with at most one
            record per minute. Missing minutes are omitted. A known line
            with no records returns an empty list.

        Raises:
            LineNotFoundError: If the line is unknown.
            ValueError: If a time zone is missing or the end precedes the start.
        """
        ...
