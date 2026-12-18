class Investigation:
    """Validated parameters shared by all tools in one investigation.

    Attributes:
        line_id: Production line selected by the user.
        period_hours: Whole hours ending at the last complete minute.
        baseline_units_per_hour: Expected normal output.
        dashboard_units_per_hour: Reported reading to verify independently.
    """

    def __init__(
        self,
        line_id: int,
        period_hours: int,
        baseline_units_per_hour: int,
        dashboard_units_per_hour: int,
    ) -> None:
        self.line_id = line_id
        self.period_hours = period_hours
        self.baseline_units_per_hour = baseline_units_per_hour
        self.dashboard_units_per_hour = dashboard_units_per_hour
