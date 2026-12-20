"""Russian console text for intake questions and observed diagnostic results."""

from tracepilot.agents.intake.response import IntakeResponse
from tracepilot.events.result import EventLogsResult
from tracepilot.execution.context import DEFAULT_MAX_CALLS
from tracepilot.execution.record import ToolCallRecord
from tracepilot.production.result import ProductionCounterResult
from tracepilot.telemetry.result import TelemetryFreshnessResult
from tracepilot.tool_status import ToolStatus

FIELD_LABELS = {
    "line_id": "номер линии",
    "period_hours": "период в часах",
    "baseline_units_per_hour": "обычный выпуск в час",
    "dashboard_units_per_hour": "показание панели в единицах за час",
}
TOOL_LABELS = {
    "get_telemetry_freshness": "Телеметрия",
    "get_production_counter": "Счётчик выпуска",
    "get_event_logs": "Журнал событий",
}


def clarification(response: IntakeResponse) -> str:
    """Replace technical questions with a human-readable list of missing inputs."""
    question = response.clarification_question or ""
    missing = response.draft.missing_fields
    lower = question.lower()
    has_russian = any("а" <= c <= "я" for c in lower)
    has_technical_terms = "_" in question or any(
        c.isascii() and c.isalpha() for c in question
    )
    # A model may correctly identify a missing rate but ask for a total.
    needs_panel = "dashboard_units_per_hour" in missing
    asks_for_panel = "панел" in lower or "табло" in lower
    if has_russian and not has_technical_terms and (not needs_panel or asks_for_panel):
        return question

    if missing == ["baseline_units_per_hour", "dashboard_units_per_hour"]:
        return "Какой обычно выпуск в час и сколько единиц в час показывает панель?"
    labels = [FIELD_LABELS[key] for key in missing]
    return f"Уточните, пожалуйста, {', '.join(labels)}."


def format_age(seconds: int) -> str:
    """Display elapsed time including sub-minute differences and full days."""
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    parts = [(days, "д"), (hours, "ч"), (minutes, "мин"), (seconds, "с")]
    return " ".join(f"{n} {unit}" for n, unit in parts if n) or "0 с"


def _observation(record: ToolCallRecord) -> str:
    """Keep unknown values, zeros and read errors distinct."""
    result = record.result
    if result is None:
        return "ошибка выполнения проверки"
    if result.status == ToolStatus.ERROR:
        return "ошибка получения данных"
    if isinstance(result, TelemetryFreshnessResult):
        if result.age_seconds is None:
            return "нет сведений об обновлениях"
        return f"с последнего обновления прошло {format_age(result.age_seconds)}"
    if isinstance(result, ProductionCounterResult):
        coverage = f"{result.received_records} из {result.expected_records} мин"
        rate = result.observed_units_per_hour
        if rate is None:
            return f"нет показаний, покрытие {coverage}"
        return (
            f"средний выпуск за измеренные минуты {rate:g} ед./ч, "
            f"покрытие {coverage} ({result.coverage_label})"
        )
    if isinstance(result, EventLogsResult):
        return f"записей за период — {len(result.events or ())}"
    raise TypeError("Неизвестный тип результата инструмента")


def show_record(record: ToolCallRecord) -> None:
    """Print one completed check without calling the tool a second time."""
    name = TOOL_LABELS[record.tool_name]
    print(f"Проверка {record.call_number} из {DEFAULT_MAX_CALLS}. {name} — {_observation(record)}.")
