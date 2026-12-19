"""Read text from ADK events without executing the requested tools again."""

from contextlib import aclosing

from google.adk.agents.run_config import RunConfig
from google.adk.events import Event
from google.adk.runners import InMemoryRunner
from google.adk.sessions import Session
from google.genai import types


class AgentResponseError(RuntimeError):
    """ADK reported an error or completed without visible final text."""


def final_text(event: Event) -> str | None:
    """Extract the visible text of one final response, in part order.

    Returns:
        None for intermediate events or events without visible text.

    Raises:
        RuntimeError: If ADK reports an agent error, even on a final event.
    """
    if event.error_code:
        if "timeout" in event.error_code.lower():
            raise AgentResponseError("Агент не успел ответить за отведённое время.")
        raise AgentResponseError("Не удалось получить ответ агента из-за сбоя.")
    if event.partial or not event.is_final_response() or not event.content or not event.content.parts:
        return None

    text = "".join(
        part.text for part in event.content.parts if part.text and not part.thought
    )
    return text if text.strip() else None


async def run_turn(
    runner: InMemoryRunner,
    session: Session,
    message: str,
    *,
    run_config: RunConfig | None = None,
    missing_text_error: str = "Агент не вернул итоговый текстовый ответ",
) -> str:
    """Send the unchanged message and consume the entire event stream.

    Keep the last visible final response, ignoring partial and thought parts.
    Stream and ADK errors propagate even after a visible response was received.
    """
    content = types.Content(role="user", parts=[types.Part.from_text(text=message)])
    answer = None
    events = runner.run_async(
        user_id=session.user_id,
        session_id=session.id,
        new_message=content,
        run_config=run_config,
    )
    async with aclosing(events):
        async for event in events:
            text = final_text(event)
            if text is not None:
                answer = text
    if answer is None:
        raise AgentResponseError(missing_text_error)
    return answer
