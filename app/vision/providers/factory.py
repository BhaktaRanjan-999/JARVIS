"""Factory for instantiating configured Vision providers."""

from typing import Optional

from app.config.settings import AISettings, VisionSettings
from app.vision.providers.base import BaseVisionProvider
from app.vision.providers.local_provider import LocalVisionProvider
from app.vision.providers.mock import MockVisionProvider
from app.vision.providers.openai_provider import OpenAIVisionProvider


def get_vision_provider(
    vision_settings: Optional[VisionSettings] = None,
    ai_settings: Optional[AISettings] = None,
) -> BaseVisionProvider:
    """Resolve and instantiate configured Vision provider based on settings."""
    v_set = vision_settings or VisionSettings()
    ptype = (v_set.provider or "mock").strip().lower()

    if ptype == "openai":
        return OpenAIVisionProvider(v_set, ai_settings)
    elif ptype in ("local", "ollama"):
        return LocalVisionProvider(v_set, ai_settings)
    return MockVisionProvider()
