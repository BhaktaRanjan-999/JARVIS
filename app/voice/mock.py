"""Mock audio, wake-word, STT, and TTS providers for deterministic automated testing."""

import time
from typing import Callable, List, Optional
from app.voice.audio import AudioInput, AudioOutput
from app.voice.interfaces import (
    SpeechToTextProvider,
    TextToSpeechProvider,
    TranscriptionResult,
    WakeWordProvider,
)


class MockAudioInput(AudioInput):
    """Mock microphone capture device."""

    def __init__(self):
        self._active = False
        self._callback: Optional[Callable[[bytes], None]] = None
        self._devices = ["Default Virtual Microphone", "Mock USB Mic"]
        self._current_device = self._devices[0]

    def start_stream(self, callback: Callable[[bytes], None]) -> None:
        self._active = True
        self._callback = callback

    def stop_stream(self) -> None:
        self._active = False
        self._callback = None

    def read_chunk(self) -> bytes:
        return b"\x00" * 512

    def push_chunk(self, chunk: bytes) -> None:
        """Helper to simulate an incoming microphone audio chunk."""
        if self._active and self._callback:
            self._callback(chunk)

    def is_active(self) -> bool:
        return self._active

    def list_devices(self) -> List[str]:
        return list(self._devices)

    def set_device(self, device_name: str) -> None:
        if device_name not in self._devices:
            raise ValueError(f"Unknown device '{device_name}'")
        self._current_device = device_name


class MockAudioOutput(AudioOutput):
    """Mock speaker audio output device."""

    def __init__(self):
        self._playing = False
        self._volume = 1.0
        self._played_audio: List[bytes] = []
        self._devices = ["Default Virtual Speakers", "Mock Headphones"]
        self._current_device = self._devices[0]

    def play(self, audio_data: bytes) -> None:
        self._playing = True
        self._played_audio.append(audio_data)
        self._playing = False

    def stop(self) -> None:
        self._playing = False

    def is_playing(self) -> bool:
        return self._playing

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, volume))

    def list_devices(self) -> List[str]:
        return list(self._devices)

    def set_device(self, device_name: str) -> None:
        if device_name not in self._devices:
            raise ValueError(f"Unknown device '{device_name}'")
        self._current_device = device_name


class MockWakeWordProvider(WakeWordProvider):
    """Mock wake-word detector with programmatic trigger and sensitivity control."""

    def __init__(self, phrase: str = "Hey JARVIS", sensitivity: float = 0.6):
        self._phrase = phrase
        self._sensitivity = sensitivity
        self._listening = False
        self._on_wake: Optional[Callable[[], None]] = None
        self._selected_mic: Optional[str] = None

    @property
    def name(self) -> str:
        return "mock_wakeword"

    @property
    def wake_phrase(self) -> str:
        return self._phrase

    @property
    def sensitivity(self) -> float:
        return self._sensitivity

    def start(self, on_wake: Callable[[], None]) -> None:
        self._listening = True
        self._on_wake = on_wake

    def stop(self) -> None:
        self._listening = False

    def is_listening(self) -> bool:
        return self._listening

    def process_audio(self, chunk: bytes) -> bool:
        """Detects simulated wake word if chunk contains b'WAKE'."""
        if self._listening and b"WAKE" in chunk:
            if self._on_wake:
                self._on_wake()
            return True
        return False

    def trigger_wake(self) -> None:
        """Simulate immediate wake-word trigger for testing."""
        if self._listening and self._on_wake:
            self._on_wake()

    def set_phrase(self, phrase: str) -> None:
        self._phrase = phrase

    def set_sensitivity(self, sensitivity: float) -> None:
        self._sensitivity = max(0.0, min(1.0, sensitivity))

    def set_microphone(self, device_name: Optional[str]) -> None:
        self._selected_mic = device_name


class MockSTTProvider(SpeechToTextProvider):
    """Mock Speech-to-Text provider with configurable transcriptions and fault injection."""

    def __init__(self, default_text: str = "System status report", language: str = "en-US"):
        self.default_text = default_text
        self._language = language
        self.should_fail = False
        self.available = True

    @property
    def name(self) -> str:
        return "mock_stt"

    @property
    def language(self) -> str:
        return self._language

    def set_language(self, language: str) -> None:
        self._language = language

    def is_available(self) -> bool:
        return self.available

    def transcribe(self, audio_data: bytes) -> TranscriptionResult:
        if self.should_fail:
            raise RuntimeError("STT transcription service failed.")
        return TranscriptionResult(
            text=self.default_text,
            confidence=0.98,
            language=self._language,
            is_silent=False,
        )


class MockTTSProvider(TextToSpeechProvider):
    """Mock Text-to-Speech provider supporting speed, volume, and simulated speech interruption."""

    def __init__(self):
        self.spoken_texts: List[str] = []
        self._is_speaking = False
        self._speed = 1.0
        self._volume = 1.0
        self._voices = ["JARVIS-Male", "FRIDAY-Female"]
        self._current_voice = self._voices[0]
        self._current_device: Optional[str] = None
        self.should_fail = False
        self.was_interrupted = False

    @property
    def name(self) -> str:
        return "mock_tts"

    def speak(self, text: str, interrupt_check: Optional[Callable[[], bool]] = None) -> None:
        if self.should_fail:
            raise RuntimeError("TTS speech synthesis failed.")

        self._is_speaking = True
        self.was_interrupted = False
        self.spoken_texts.append(text)

        # Simulate gradual speech chunk output, polling interrupt_check
        steps = 25
        for _ in range(steps):
            if interrupt_check and interrupt_check():
                self.was_interrupted = True
                self.stop()
                return
            time.sleep(0.02)

        self._is_speaking = False

    def stop(self) -> None:
        self._is_speaking = False
        self.was_interrupted = True

    def is_speaking(self) -> bool:
        return self._is_speaking

    def set_speed(self, speed: float) -> None:
        self._speed = max(0.5, min(2.0, speed))

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, volume))

    def list_voices(self) -> List[str]:
        return list(self._voices)

    def set_voice(self, voice_name: str) -> None:
        if voice_name not in self._voices:
            raise ValueError(f"Unknown voice '{voice_name}'")
        self._current_voice = voice_name

    def set_output_device(self, device_name: Optional[str]) -> None:
        self._current_device = device_name
