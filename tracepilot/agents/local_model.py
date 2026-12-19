"""Shared configuration for the two local agents."""

from google.adk.models.lite_llm import LiteLlm


def create_local_model() -> LiteLlm:
    """Create a local Qwen adapter with thinking disabled for interactive use."""
    return LiteLlm(
        model="ollama_chat/qwen3.5:9b",
        api_base="http://127.0.0.1:11434",
        reasoning_effort="none",
        temperature=0,
    )
