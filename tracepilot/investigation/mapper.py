"""Build the same domain object from a structured request or a conversation."""

from tracepilot.investigation.draft import InvestigationDraft
from tracepilot.investigation.model import Investigation
from tracepilot.investigation.request import InvestigationRequest


def to_investigation(request: InvestigationRequest) -> Investigation:
    """Create an investigation from a validated, fully specified request."""
    return Investigation(**request.model_dump())


def draft_to_investigation(draft: InvestigationDraft) -> Investigation:
    """Convert a complete draft without guessing missing values.

    Args:
        draft: Validated parameters collected during the conversation.

    Returns:
        A new investigation with the user's line, period and hourly rates.

    Raises:
        ValueError: If any parameter is still missing.
    """
    missing = draft.missing_fields
    if missing:
        raise ValueError(f"Missing investigation fields: {', '.join(missing)}")
    return Investigation(**draft.model_dump())
