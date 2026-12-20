from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tracepilot.investigation.draft import InvestigationDraft


class IntakeResponse(BaseModel):
    """One intake turn with a clarification question only for incomplete drafts."""

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    draft: InvestigationDraft
    clarification_question: str | None = Field(
        default=None,
        min_length=1,
        description="One question about missing values, or null for a complete draft.",
    )

    @model_validator(mode="after")
    def validate_consistency(self) -> Self:
        is_complete = self.draft.is_complete
        has_question = self.clarification_question is not None
        if is_complete and has_question:
            raise ValueError("A complete draft cannot include a clarification question")
        if not is_complete and not has_question:
            raise ValueError("An incomplete draft requires a clarification question")
        return self
