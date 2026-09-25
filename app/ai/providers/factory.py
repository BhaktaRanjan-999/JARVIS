"""Factory for creating AI provider instances based on configuration."""

from app.ai.base import BaseAIProvider
from app.ai.providers.mock import MockAIProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.config.settings import AISettings
from app.logging import get_logger

logger = get_logger("ai.factory")


def get_ai_provider(settings: AISettings) -> BaseAIProvider:
    """Instantiate configured AI provider, falling back to mock provider if unavailable."""
    provider_name = settings.provider.lower()

    if provider_name == "openai":
        provider = OpenAIProvider(settings)
        if provider.is_available():
            return provider
        logger.warning("OpenAI requested but API key not found. Falling back to MockAIProvider.", event="ai_fallback")
        return MockAIProvider()

    elif provider_name == "mock":
        return MockAIProvider()

    logger.warning(
        f"Unknown or unconfigured AI provider '{provider_name}'. Falling back to MockAIProvider.",
        event="ai_unknown_provider",
    )
    return MockAIProvider()
