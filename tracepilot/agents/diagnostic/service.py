from collections.abc import Callable
from datetime import datetime

from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig
from google.adk.runners import InMemoryRunner

from tracepilot.agents.diagnostic.agent import create_diagnostic_agent
from tracepilot.agents.responses import AgentResponseError, run_turn
from tracepilot.events.repository import EventRepository
from tracepilot.execution.context import AgentContext
from tracepilot.execution.executor import ToolExecutor
from tracepilot.execution.record import ToolCallRecord
from tracepilot.execution.registry import build_tool_registry
from tracepilot.investigation.model import Investigation
from tracepilot.production.repository import ProductionRepository
from tracepilot.production.result import ProductionCounterResult
from tracepilot.telemetry.repository import TelemetryRepository
from tracepilot.tool_status import ToolStatus


def _checked_report(context: AgentContext, answer: str | None) -> str:
    """Keep an unsupported full-period production claim out of the report.

    The model selects all checks. Python supplies the counter facts; only a
    complete read permits adding a clearly labelled model interpretation.
    """
    if not context.tool_call_history:
        raise AgentResponseError("Диагностический агент не выполнил ни одной проверки")
    for record in context.tool_call_history:
        result = record.result
        if not isinstance(result, ProductionCounterResult):
            continue
        if result.status == ToolStatus.SUCCESS:
            interpretation = f"Предположение модели: {answer}\n\n" if answer else ""
            return (
                f"Независимый счётчик зарегистрировал {result.observed_units} ед. "
                f"за {result.received_records} мин. "
                f"Средний выпуск: {result.observed_units_per_hour:g} ед./ч.\n"
                f"{interpretation}"
                "Счётчик подтверждает средний выпуск за период. По среднему "
                "нельзя исключить краткие остановки или установить их причину."
            )
        if result.status == ToolStatus.ERROR:
            return "Не удалось прочитать независимый счётчик. Изменение выпуска подтвердить нельзя."
        received = result.received_records
        if received:
            missing = result.expected_records - received
            return (
                f"Счётчик зарегистрировал {result.observed_units} ед. за "
                f"{received} из {result.expected_records} мин "
                f"({result.coverage_label}). "
                f"За остальные {missing} мин данных нет. "
                "Выпуск за весь период и причину расхождения установить нельзя. "
                "Проверьте пропуски в записях счётчика."
            )
        return "Нет показаний независимого счётчика. Изменение выпуска подтвердить нельзя."
    return "Показания независимого счётчика не получены. Изменение выпуска не подтверждено."


async def run_diagnosis(
    investigation: Investigation,
    *,
    current_time: datetime,
    telemetry: TelemetryRepository,
    production: ProductionRepository,
    events: EventRepository,
    on_record: Callable[[ToolCallRecord], None] | None = None,
) -> str:
    """Investigate a mapped request using its repositories and a fresh budget.

    The model chooses checks through one executor with five available calls.
    Each invocation owns its runner and session; synchronous tools run on the
    event loop without a worker pool, so a batch cannot race the shared budget.
    Allow up to eight model calls for the initial turn. If that turn finishes
    with just a promise and no checks, ask once more in the same session.
    The second turn allows seven model calls and reuses the same tool budget.

    Args:
        investigation: Mapped line, period and reported production rates.
        current_time: Timezone-aware reference time shared by all checks.
        telemetry: Source of the latest telemetry timestamp.
        production: Source of independent production counts.
        events: Source of production line events.
        on_record: Optional observer passed unchanged to the diagnostic agent.

    Returns:
        The model's diagnosis for full coverage, or a factual summary when
        the independent counter cannot establish the full-period output. An ADK
        response error with usable counter observations yields facts and an
        explicit failure notice. Other exceptions propagate unchanged.

    Raises:
        RuntimeError: Execution fails or no final text response is produced.
            Also raised when the agent returns text without starting any checks.
        LlmCallsLimitExceededError: A turn exhausts its model-call allowance
            without usable counter observations.
    """
    registry = build_tool_registry(
        investigation, current_time, telemetry, production, events
    )
    context = AgentContext(investigation, registry)

    agent = create_diagnostic_agent(ToolExecutor(context), on_record=on_record)
    prompt = (
        f"On production line {investigation.line_id}, over the last "
        f"{investigation.period_hours} hours, the dashboard reports "
        f"{investigation.dashboard_units_per_hour} units per hour against a "
        f"baseline of {investigation.baseline_units_per_hour} units per hour. "
        f"Reference time: {current_time.isoformat()}. "
        "Investigate and explain the possible cause."
    )
    async with InMemoryRunner(agent=agent, app_name="tracepilot") as runner:
        session = await runner.session_service.create_session(
            app_name=runner.app_name, user_id="local_user"
        )
        try:
            answer = await run_turn(
                runner, session, prompt,
                run_config=RunConfig(max_llm_calls=8),
                missing_text_error="Диагностический агент не вернул итоговый текстовый ответ",
            )
            if not context.tool_call_history:
                answer = await run_turn(
                    runner,
                    session,
                    "No checks ran. Call the relevant tools now, then report in Russian.",
                    run_config=RunConfig(max_llm_calls=7),
                )
        except (AgentResponseError, LlmCallsLimitExceededError):
            if not any(
                isinstance(record.result, ProductionCounterResult)
                and record.result.received_records
                for record in context.tool_call_history
            ):
                raise
            facts = _checked_report(context, None)
            return f"{facts}\nПроизошёл сбой ответа агента. Приведены только проверенные показания."
    return _checked_report(context, answer)
