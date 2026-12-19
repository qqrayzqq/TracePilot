from bisect import bisect_left
from datetime import UTC, datetime
from itertools import pairwise

from tracepilot.exceptions import DuplicateProductionRecordError, LineNotFoundError
from tracepilot.production.record import ProductionRecord


def _period_start(record: ProductionRecord) -> datetime:
    return record.period_start


class InMemoryProductionRepository:
    """Index production records by line and minute for read-only queries."""

    def __init__(self, records: dict[int, list[ProductionRecord]]) -> None:
        """Build a sorted index without changing the caller's lists.

        Args:
            records: Records grouped by line ID, including empty lines.

        Raises:
            ValueError: If a record belongs to a different line.
            DuplicateProductionRecordError: If a line has two records for one minute.
        """
        self._records: dict[int, list[ProductionRecord]] = {}
        for line_id, line_records in records.items():
            for record in line_records:
                if record.line_id != line_id:
                    raise ValueError(
                        f"Record for line {record.line_id} was grouped under line {line_id}"
                    )

            ordered = sorted(line_records, key=_period_start)
            for previous, current in pairwise(ordered):
                if previous.period_start == current.period_start:
                    raise DuplicateProductionRecordError(line_id, current.period_start)

            self._records[line_id] = ordered

    def get_production_records(
        self,
        line_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> list[ProductionRecord]:
        """Return records in [start_time, end_time), ordered by minute.

        Args:
            line_id: Identifier of the production line.
            start_time: Inclusive start with a time zone.
            end_time: Exclusive end with a time zone.

        Returns:
            A new list of recorded minutes, possibly empty.

        Raises:
            LineNotFoundError: If the line is unknown.
            ValueError: If a time zone is missing or the end precedes the start.
        """
        if line_id not in self._records:
            raise LineNotFoundError(line_id)
        if start_time.utcoffset() is None or end_time.utcoffset() is None:
            raise ValueError("Both interval boundaries must include a time zone")

        start = start_time.astimezone(UTC)
        end = end_time.astimezone(UTC)
        if end < start:
            raise ValueError("end_time must not precede start_time")

        records = self._records[line_id]
        left = bisect_left(records, start, key=_period_start)
        right = bisect_left(records, end, lo=left, key=_period_start)
        return records[left:right]
