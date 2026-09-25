"""Voice and wake-word abstract interfaces."""

from abc import ABC, abstractmethod
from typing import Callable, Optional


class BaseWakeWordService(ABC):
    """Abstract interface for background wake-word listener."""

    @abstractmethod
    def start(self, on_wake: Callable[[], None]) -> None:
        """Begin background listening loop for wake-word."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Halt wake-word listening loop."""
        pass

    @abstractmethod
    def is_listening(self) -> bool:
        """Return True if currently active and listening."""
        pass


class BaseVoiceService(ABC):
    """Abstract interface for speech synthesis (TTS) and speech recognition (STT)."""

    @abstractmethod
    def speak(self, text: str) -> None:
        """Synthesize and vocalize output speech."""
        pass

    @abstractmethod
    def listen_and_transcribe(self) -> Optional[str]:
        """Record microphone input and return transcribed text."""
        pass
