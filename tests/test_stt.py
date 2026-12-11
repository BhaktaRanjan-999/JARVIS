"""Tests for Speech-to-Text providers and transcription error handling."""

import pytest
from app.config.settings import VoiceSettings
from app.voice.mock import MockSTTProvider
from app.voice.stt.provider import LocalSystemSTTProvider, create_stt_provider


def test_mock_stt_provider_transcription_and_language():
    """Verify mock STT provider transcribes audio and accepts language updates."""
    provider = MockSTTProvider(default_text="Open browser", language="en-US")
    assert provider.name == "mock_stt"
    assert provider.language == "en-US"
    assert provider.is_available()

    result = provider.transcribe(b"dummy_pcm_audio_bytes")
    assert result == "Open browser"

    provider.set_language("en-GB")
    assert provider.language == "en-GB"


def test_mock_stt_provider_failure_handling():
    """Verify STT provider error handling when transcription fails."""
    provider = MockSTTProvider()
    provider.should_fail = True

    with pytest.raises(RuntimeError, match="STT transcription service failed"):
        provider.transcribe(b"corrupted_audio")


def test_local_system_stt_provider():
    """Verify local system STT fallback provider operations."""
    provider = LocalSystemSTTProvider(language="en-US")
    assert provider.name == "system_local_stt"
    assert provider.is_available()

    result = provider.transcribe(b"Simulated voice command query")
    assert result == "JARVIS report status"

    with pytest.raises(RuntimeError, match="Empty audio data"):
        provider.transcribe(b"")

    provider.set_language("fr-FR")
    assert provider.language == "fr-FR"


def test_stt_factory_creation():
    """Verify STT provider factory respects engine configuration."""
    settings_mock = VoiceSettings(stt_engine="mock", language="en-US")
    provider_mock = create_stt_provider(settings_mock)
    assert isinstance(provider_mock, MockSTTProvider)

    settings_system = VoiceSettings(stt_engine="system", language="en-US")
    provider_system = create_stt_provider(settings_system)
    assert isinstance(provider_system, LocalSystemSTTProvider)
