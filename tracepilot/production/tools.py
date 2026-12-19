from datetime import datetime

from tracepilot.exceptions import LineNotFoundError
from tracepilot.investigation.window import completed_minute_window
from tracepilot.production.repository import ProductionRepository
from tracepilot.production.result import ProductionCounterResult


def get_production_counter(
    line_id: int,
    period_hours: int,
    current_time: datetime,
    repository: ProductionRepository,
) -> ProductionCounterResult:
    """Read production counts for an interval ending at the last full minute.

    Args:
        line_id: Production line from the validated investigation.
        period_hours: Positive number of hours to inspect.
        current_time: Timezone-aware reference time for the investigation.
        repository: Independent source of per-minute production counts.

    Returns:
        Observed production and coverage, or an error for a failed read.

    Raises:
        ValueError: If the reference time is naive or the period is not positive.
    """
    start_time, end_time = completed_minute_window(current_time, period_hours)

    try:
        records = repository.get_production_records(line_id, start_time, end_time)
    except (LineNotFoundError, TimeoutError, ConnectionError) as error:
        if isinstance(error, TimeoutError):
            message = "Production counter timed out"
        elif isinstance(error, ConnectionError):
            message = "Could not connect to the production counter"
        else:
            message = str(error)
        return ProductionCounterResult(
            line_id=line_id,
            start_time=start_time,
            end_time=end_time,
            error_message=message,
        )

    return ProductionCounterResult(
        line_id=line_id,
        start_time=start_time,
        end_time=end_time,
        received_records=len(records),
        observed_units=sum(record.produced_units for record in records) if records else None,
    )
