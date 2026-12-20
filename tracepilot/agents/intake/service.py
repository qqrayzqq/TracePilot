"""Process one turn of the conversation that collects investigation parameters."""

from google.adk.runners import InMemoryRunner
from google.adk.sessions import Session

from tracepilot.agents.intake.response import IntakeResponse
from tracepilot.agents.responses import run_turn


async def process_message(
    runner: InMemoryRunner,
    session: Session,
    message: str,
) -> IntakeResponse:
    """Send a user message and validate the intake agent's final JSON.

    Args:
        runner: Runner that owns the intake session.
        session: Conversation reused across clarification turns.
        message: Latest user input.

    Returns:
        A draft and, if incomplete, a question about missing parameters.

    Raises:
        RuntimeError: If ADK reports an error or supplies no final text.
        ValidationError: If the response does not satisfy IntakeResponse.
    """
    answer = await run_turn(
        runner, session, message,
        missing_text_error="Агент не вернул параметры расследования.",
    )
    return IntakeResponse.model_validate_json(answer)
