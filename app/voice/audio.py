"""Hardware audio input and output abstract interfaces."""

from abc import ABC, abstractmethod
from typing import Callable, List, Optional


class AudioInput(ABC):
    """Abstract interface for audio capture (microphone input)."""

    @abstractmethod
    def start_stream(self, callback: Callable[[bytes], None]) -> None:
        """Begin continuous audio capture, streaming chunks to the callback."""
        pass

    @abstractmethod
    def stop_stream(self) -> None:
        """Halt continuous audio stream."""
        pass

    @abstractmethod
    def read_chunk(self) -> bytes:
        """Synchronously read a single buffer chunk of raw audio."""
        pass

    @abstractmethod
    def is_active(self) -> bool:
        """Check whether audio input capture is currently active."""
        pass

    @abstractmethod
    def list_devices(self) -> List[str]:
        """List names of available audio input capture devices."""
        pass

    @abstractmethod
    def set_device(self, device_name: str) -> None:
        """Select active audio input capture device by name."""
        pass

    def record_phrase(
        self,
        max_duration: float = 6.0,
        min_duration: float = 1.0,
        silence_timeout: float = 1.0,
        energy_threshold: float = 120.0,
        interrupt_check: Optional[Callable[[], bool]] = None,
    ) -> bytes:
        """Capture continuous user speech utterance with voice activity detection."""
        return self.read_chunk()


class AudioOutput(ABC):
    """Abstract interface for audio playback (speaker output)."""

    @abstractmethod
    def play(self, audio_data: bytes) -> None:
        """Play raw audio buffer through selected speaker device."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Immediately halt audio playback."""
        pass

    @abstractmethod
    def is_playing(self) -> bool:
        """Check whether audio playback is currently in progress."""
        pass

    @abstractmethod
    def set_volume(self, volume: float) -> None:
        """Set output playback volume (0.0 to 1.0)."""
        pass

    @abstractmethod
    def list_devices(self) -> List[str]:
        """List names of available audio output playback devices."""
        pass

    @abstractmethod
    def set_device(self, device_name: str) -> None:
        """Select active audio output device by name."""
        pass
