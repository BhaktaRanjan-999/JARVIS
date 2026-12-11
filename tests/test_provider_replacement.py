"""Tests for dynamic runtime replacement of voice providers."""

import time
from typing import Callable, Optional
from app.config.settings import Settings, VoiceSettings, WakeWordSettings
from app.voice.audio import AudioInput, AudioOutput
from app.voice.interfaces import SpeechToTextProvider, TextToSpeechProvider, WakeWordProvider
from app.voice.mock import (
    MockAudioInput,
    MockAudioOutput,
    MockSTTProvider,
    MockTTSProvider,
    MockWakeWordProvider,
)
from app.voice.orchestrator import VoicePipelineOrchestrator
from app.voice.states import VoiceState


class CustomSTTProvider(SpeechToTextProvider):
    """Custom replacement STT provider for runtime swapping tests."""

    @property
    def name(self) -> str:
        return "custom_stt"

    @property
    def language(self) -> str:
        return "en-CA"

    def set_language(self, language: str) -> None:
        pass

    def is_available(self) -> bool:
        return True

    def transcribe(self, audio_data: bytes) -> str:
        return "Custom transcribed query"


class CustomTTSProvider(TextToSpeechProvider):
    """Custom replacement TTS provider for runtime swapping tests."""

    def __init__(self):
        self.invoked_texts = []

    @property
    def name(self) -> str:
        return "custom_tts"

    def speak(self, text: str, interrupt_check: Optional[Callable[[], bool]] = None) -> None:
        self.invoked_texts.append(text)

    def stop(self) -> None:
        pass

    def is_speaking(self) -> bool:
        return False

    def set_speed(self, speed: float) -> None:
        pass

    def set_volume(self, volume: float) -> None:
        pass

    def list_voices(self):
        return ["Custom-Voice"]

    def set_voice(self, voice_name: str) -> None:
        pass

    def set_output_device(self, device_name: Optional[str]) -> None:
        pass


def test_dynamic_provider_replacement():
    """Verify runtime swapping of STT, TTS, and WakeWord providers."""
    settings = Settings(
        voice=VoiceSettings(enabled=True, tts_engine="mock", stt_engine="mock"),
        wakeword=WakeWordSettings(enabled=True, engine="mock"),
    )

    orchestrator = VoicePipelineOrchestrator(
        settings=settings,
        audio_input=MockAudioInput(),
        audio_output=MockAudioOutput(),
        wakeword_provider=MockWakeWordProvider(),
        stt_provider=MockSTTProvider(default_text="Old STT output"),
        tts_provider=MockTTSProvider(),
    )

    orchestrator.start()
    assert orchestrator.wakeword_provider.name == "mock_wakeword"
    assert orchestrator.stt_provider.name == "mock_stt"
    assert orchestrator.tts_provider.name == "mock_tts"

    # 1. Swap STT Provider
    custom_stt = CustomSTTProvider()
    orchestrator.set_stt_provider(custom_stt)
    assert orchestrator.stt_provider.name == "custom_stt"

    # 2. Swap TTS Provider
    custom_tts = CustomTTSProvider()
    orchestrator.set_tts_provider(custom_tts)
    assert orchestrator.tts_provider.name == "custom_tts"

    # 3. Swap WakeWord Provider
    new_wakeword = MockWakeWordProvider(phrase="Hey Computer")
    orchestrator.set_wakeword_provider(new_wakeword)
    assert orchestrator.wakeword_provider.wake_phrase == "Hey Computer"
    assert new_wakeword.is_listening()

    # 4. Trigger wake on the new wakeword provider and verify new providers handle the pipeline
    new_wakeword.trigger_wake()

    timeout = time.time() + 3.0
    while orchestrator.state != VoiceState.LISTENING_FOR_WAKEWORD and time.time() < timeout:
        time.sleep(0.05)

    # Verify custom TTS received the response processed from custom STT
    assert len(custom_tts.invoked_texts) == 1
    assert "Custom transcribed query" in custom_tts.invoked_texts[0]

    orchestrator.stop()
