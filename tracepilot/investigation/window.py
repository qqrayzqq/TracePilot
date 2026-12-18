from datetime import UTC, datetime, timedelta


def completed_minute_window(
    current_time: datetime, period_hours: int
) -> tuple[datetime, datetime]:
    """Return a UTC interval ending at the start of the current minute."""
    if current_time.utcoffset() is None:
        raise ValueError("current_time must include a time zone")
    if period_hours <= 0:
        raise ValueError("period_hours must be positive")

    end = current_time.astimezone(UTC).replace(second=0, microsecond=0)
    return end - timedelta(hours=period_hours), end
