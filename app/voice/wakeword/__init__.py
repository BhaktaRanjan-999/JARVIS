"""Wake-word detection package."""

from app.voice.wakeword.provider import LightweightWakeWordProvider, create_wakeword_provider
from app.voice.wakeword.service import PlaceholderWakeWordService

__all__ = [
    "LightweightWakeWordProvider",
    "create_wakeword_provider",
    "PlaceholderWakeWordService",
]
