"""Abstract interfaces for WakeWord, Speech-to-Text, and Text-to-Speech providers."""

from abc import ABC, abstractmethod
from typing import Callable, List, Optional


class WakeWordProvider(ABC):
    """Abstract interface for local lightweight wake-word detector.

    Processes microphone audio locally without cloud streaming for privacy and latency.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier."""
        pass

    @property
    @abstractmethod
    def wake_phrase(self) -> str:
        """Active trigger phrase (e.g. 'Hey JARVIS')."""
        pass

    @property
    @abstractmethod
    def sensitivity(self) -> float:
        """Detection sensitivity threshold (0.0 to 1.0)."""
        pass

    @abstractmethod
    def start(self, on_wake: Callable[[], None]) -> None:
        """Start listening for the wake word."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Halt wake-word detection."""
        pass

    @abstractmethod
    def is_listening(self) -> bool:
        """Check whether the wake detector is actively listening."""
        pass

    @abstractmethod
    def process_audio(self, chunk: bytes) -> bool:
        """Process a chunk of raw PCM audio. Returns True if wake word detected."""
        pass

    @abstractmethod
    def set_phrase(self, phrase: str) -> None:
        """Update wake phrase."""
        pass

    @abstractmethod
    def set_sensitivity(self, sensitivity: float) -> None:
        """Update detector sensitivity."""
        pass

    @abstractmethod
    def set_microphone(self, device_name: Optional[str]) -> None:
        """Select specific audio capture device for wake detection."""
        pass


from typing import Any, Callable, List, Optional
from pydantic import BaseModel, Field


class TranscriptionResult(BaseModel):
    """Structured transcription output matching JARVIS voice specifications.

    Example:
        {
            "text": "open Chrome",
            "confidence": 0.95
        }
    """
    text: str = Field(default="", description="Recognized speech text")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Recognition confidence score")
    language: Optional[str] = Field(default=None, description="Recognition language code")
    is_silent: bool = Field(default=False, description="Whether input was silence or empty")

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)

    def __str__(self) -> str:
        return self.text

    def __bool__(self) -> bool:
        return bool(self.text.strip())

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, str):
            return self.text == other
        return super().__eq__(other)

    def strip(self, *args, **kwargs) -> str:
        return self.text.strip(*args, **kwargs)


class SpeechToTextProvider(ABC):
    """Abstract interface for speech transcription."""

    @property
    @abstractmethod
    def name(self) -> str:
        """STT provider identifier."""
        pass

    @property
    @abstractmethod
    def language(self) -> str:
        """Current language code (e.g. 'en-US')."""
        pass

    @abstractmethod
    def set_language(self, language: str) -> None:
        """Set recognition language."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check whether STT provider engine/model is operational."""
        pass

    @abstractmethod
    def transcribe(self, audio_data: bytes) -> TranscriptionResult:
        """Transcribe speech audio buffer into structured result. Raises RuntimeError on failure."""
        pass


class TextToSpeechProvider(ABC):
    """Abstract interface for speech synthesis."""

    @property
    @abstractmethod
    def name(self) -> str:
        """TTS provider identifier."""
        pass

    @abstractmethod
    def speak(self, text: str, interrupt_check: Optional[Callable[[], bool]] = None) -> None:
        """Synthesize and vocalize text.

        Must periodically poll interrupt_check() (if provided) and immediately halt if it returns True.
        """
        pass

    @abstractmethod
    def stop(self) -> None:
        """Immediately interrupt and halt ongoing speech output."""
        pass

    @abstractmethod
    def is_speaking(self) -> bool:
        """Check whether speech synthesis is actively outputting audio."""
        pass

    @abstractmethod
    def set_speed(self, speed: float) -> None:
        """Set speech playback speed rate multiplier (e.g. 0.5 to 2.0)."""
        pass

    @abstractmethod
    def set_volume(self, volume: float) -> None:
        """Set speech output volume (0.0 to 1.0)."""
        pass

    @abstractmethod
    def list_voices(self) -> List[str]:
        """List available synthesis voice identities."""
        pass

    @abstractmethod
    def set_voice(self, voice_name: str) -> None:
        """Select active voice identity by name."""
        pass

    @abstractmethod
    def set_output_device(self, device_name: Optional[str]) -> None:
        """Select specific audio playback device."""
        pass
