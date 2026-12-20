"""Console dialogue over one shared, read-only snapshot."""

from datetime import UTC, datetime

from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.runners import InMemoryRunner
from litellm import exceptions as llm_errors
from pydantic import ValidationError

from tracepilot.agents.diagnostic.service import run_diagnosis
from tracepilot.agents.intake.agent import create_intake_agent
from tracepilot.agents.intake.service import process_message
from tracepilot.agents.responses import AgentResponseError
from tracepilot.cli.presentation import clarification, show_record
from tracepilot.investigation.mapper import draft_to_investigation
from tracepilot.investigation.model import Investigation
from tracepilot.investigation.window import completed_minute_window
from tracepilot.snapshot import LocalData


async def collect_investigation() -> Investigation | None:
    """Keep clarifications in one session. Return None on exit or end of input."""
    agent = create_intake_agent()
    async with InMemoryRunner(agent=agent, app_name="tracepilot") as runner:
        session = await runner.session_service.create_session(
            app_name=runner.app_name, user_id="local_user"
        )
        while True:
            try:
                message = input("Вы: ").strip()
            except EOFError:
                return None
            if not message:
                continue
            if message.lower() in {"exit", "quit", "выход"}:
                return None

            response = await process_message(runner, session, message)
            if response.draft.is_complete:
                return draft_to_investigation(response.draft)
            print(f"TracePilot: {clarification(response)}")


async def investigate(investigation: Investigation, source: LocalData) -> None:
    """Bind the selected line, snapshot clock and output callback to one case."""
    if investigation.line_id not in source.line_ids:
        print(f"В файле нет линии №{investigation.line_id}. Диагностика не запускалась.")
        return

    now = source.current_time or datetime.now(UTC)
    start, end = completed_minute_window(now, investigation.period_hours)
    print(
        f"Линия №{investigation.line_id} · {investigation.period_hours} ч · "
        f"норма {investigation.baseline_units_per_hour} ед./ч · "
        f"панель {investigation.dashboard_units_per_hour} ед./ч"
    )
    print(f"Период с {start:%d.%m.%Y %H:%M} до {end:%d.%m.%Y %H:%M} (UTC)")
    report = await run_diagnosis(
        investigation,
        current_time=now,
        telemetry=source.telemetry,
        production=source.production,
        events=source.events,
        on_record=show_record,
    )
    print(f"\nTracePilot: {report}")


async def chat(source: LocalData) -> None:
    """Reuse the repositories, starting independent sessions for each case."""
    if source.current_time:
        instant = source.current_time.astimezone(UTC)
        print(f"Время снимка — {instant:%d.%m.%Y %H:%M:%S} UTC. Периоды считаются от него.")
    print("Опишите проблему на линии. Для завершения введите «выход».")
    while True:
        try:
            investigation = await collect_investigation()
            if investigation is None:
                return
            await investigate(investigation, source)
        except AgentResponseError as error:
            print(f"TracePilot: {error}")
        except ValidationError:
            print("Не удалось проверить ответ агента. Опишите проблему ещё раз.")
        except (llm_errors.APIConnectionError, llm_errors.Timeout, llm_errors.ServiceUnavailableError):
            print("Нет ответа от Ollama. Проверьте доступность локальной модели.")
        except (
            llm_errors.NotFoundError, llm_errors.BadRequestError,
            llm_errors.APIError, llm_errors.InternalServerError,
        ):
            print("Ошибка локальной модели. Проверьте наличие qwen3.5:9b через ollama list.")
        except LlmCallsLimitExceededError:
            print("Модель исчерпала лимит обращений без итогового ответа.")
        except OverflowError:
            print("Период или числовое значение выходит за допустимые границы.")
        print("\nМожно начать новое расследование или ввести «выход».")
