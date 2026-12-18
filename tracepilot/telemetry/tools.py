from datetime import UTC, datetime, timedelta

from tracepilot.exceptions import LineNotFoundError
from tracepilot.telemetry.repository import TelemetryRepository
from tracepilot.telemetry.result import TelemetryFreshnessResult
from tracepilot.tool_status import ToolStatus


def get_telemetry_freshness(
    line_id: int,
    current_time: datetime,
    repository: TelemetryRepository,
) -> TelemetryFreshnessResult:
    """Retrieve the latest telemetry timestamp and calculate its age.

    Args:
        line_id: Unique identifier of the production line.
        current_time: Time at which telemetry freshness is evaluated.
        repository: Source of telemetry timestamps.

    Returns:
        TelemetryFreshnessResult containing the status, latest update
        timestamp and telemetry age in seconds.

        SUCCESS: Telemetry is available.
        NO_DATA: The line has no telemetry.
        ERROR: The line is unknown, timestamps are invalid or the source failed.
    """
    if current_time.utcoffset() is None:
        return _error_result(line_id, "Current time must include a time zone")

    try:
        last_updated_at = repository.get_last_update(line_id)
    except LineNotFoundError as error:
        return _error_result(line_id, str(error))
    except TimeoutError:
        return _error_result(line_id, "Telemetry read timed out")
    except ConnectionError:
        return _error_result(line_id, "Could not connect to telemetry")

    if last_updated_at is None:
        return TelemetryFreshnessResult(line_id=line_id, status=ToolStatus.NO_DATA)

    if last_updated_at.utcoffset() is None:
        return _error_result(line_id, "Telemetry timestamp must include a time zone")

    current_time_utc = current_time.astimezone(UTC)
    last_updated_at_utc = last_updated_at.astimezone(UTC)
    if last_updated_at_utc > current_time_utc:
        return _error_result(line_id, "Telemetry timestamp is in the future")

    age = current_time_utc - last_updated_at_utc
    return TelemetryFreshnessResult(
        line_id=line_id,
        status=ToolStatus.SUCCESS,
        last_updated_at=last_updated_at_utc,
        age_seconds=age // timedelta(seconds=1),
    )


def _error_result(line_id: int, message: str) -> TelemetryFreshnessResult:
    return TelemetryFreshnessResult(
        line_id=line_id,
        status=ToolStatus.ERROR,
        error_message=message,
    )
