from google.adk.agents import Agent

from tracepilot.agents.intake.response import IntakeResponse
from tracepilot.agents.local_model import create_local_model

INTAKE_INSTRUCTION = """\
Collect parameters for one production investigation. Return only a JSON object
with two keys, draft and clarification_question. Do not diagnose the problem.

Fill draft using only information supplied by the user in this conversation.
Keep earlier values unless the user corrects them. Use null for missing,
ambiguous or invalid values. Never invent defaults.

Read the entire message and extract all supplied fields, even in one sentence.
First identify line_id, the number attached to the production line. Then read
period_hours, the duration in whole hours. These are separate numbers.
baseline_units_per_hour is the usual rate. dashboard_units_per_hour is the
displayed rate, which can be zero. A percentage drop or a total count alone
does not specify an hourly rate.

If any draft field is null, ask one concise question in Russian only about
the missing values. Use plain text without Markdown or technical field names.
Put the question in clarification_question.
If all four values are known, set clarification_question to null. A dashboard
reading of zero counts as known.
"""


def create_intake_agent() -> Agent:
    """Collect investigation parameters and ask for any missing information."""
    return Agent(
        name="intake_agent",
        model=create_local_model(),
        instruction=INTAKE_INSTRUCTION,
        output_schema=IntakeResponse,
    )
