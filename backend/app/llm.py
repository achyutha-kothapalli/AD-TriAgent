from __future__ import annotations

from typing import Any

from langchain_openai import AzureChatOpenAI, ChatOpenAI

from app.config import Settings


def llm_client_options(settings: Settings) -> dict[str, Any] | None:
    """Return provider-specific client options without exposing secrets to callers."""
    if not settings.llm_api_key:
        return None

    options: dict[str, Any] = {"api_key": settings.llm_api_key}
    if settings.llm_provider == "azure_openai":
        options.update(
            {
                "azure_endpoint": settings.azure_openai_endpoint,
                "azure_deployment": settings.azure_openai_deployment,
                "api_version": settings.azure_openai_api_version,
            }
        )
    elif settings.llm_provider == "openai_compatible" and settings.llm_base_url:
        options["base_url"] = settings.llm_base_url.strip()
    return options


def create_chat_model(settings: Settings) -> ChatOpenAI | AzureChatOpenAI | None:
    """Create the selected server-side LangChain model without exposing credentials."""
    options = llm_client_options(settings)
    if not options or not settings.llm_model:
        return None
    common_options: dict[str, Any] = {
        "model": settings.llm_model,
        "temperature": 0.2,
        "max_tokens": 180,
        "timeout": settings.llm_timeout_seconds,
        "max_retries": 0,
    }
    if settings.llm_provider == "azure_openai":
        return AzureChatOpenAI(**common_options, **options)
    return ChatOpenAI(
        **common_options,
        **options,
    )
