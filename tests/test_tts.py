"""Tests for Text-to-Speech providers, controls, and responsive speech interruption."""

import threading
import time
import pytest
from app.config.settings import VoiceSettings
from app.voice.mock import MockTTSProvider
from app.voice.tts.provider import WindowsSapiTTSProvider, create_tts_provider


def test_mock_tts_provider_basic_synthesis_and_controls():
    """Verify TTS synthesis text recording, rate, volume, and voice selection."""
    provider = MockTTSProvider()
    assert provider.name == "mock_tts"
    assert not provider.is_speaking()

    # Rate and volume clamping
    provider.set_speed(3.5)
    assert provider._speed == 2.0
    provider.set_speed(0.1)
    assert provider._speed == 0.5

    provider.set_volume(1.8)
    assert provider._volume == 1.0
    provider.set_volume(-0.5)
    assert provider._volume == 0.0

    # Voice selection
    voices = provider.list_voices()
    assert len(voices) >= 2
    provider.set_voice(voices[1])
    assert provider._current_voice == voices[1]

    with pytest.raises(ValueError):
        provider.set_voice("NonExistentVoice")

    # Vocalize text
    provider.speak("Good morning, sir.")
    assert "Good morning, sir." in provider.spoken_texts
    assert not provider.is_speaking()


def test_mock_tts_speech_interruption_via_callback():
    """Verify speech synthesis halts immediately when interrupt condition is met."""
    provider = MockTTSProvider()
    interrupt = False

    def interrupt_checker():
        return interrupt

    # Start speech in a separate thread
    t = threading.Thread(
        target=lambda: provider.speak("This is a long synthesized response sentence.", interrupt_check=interrupt_checker)
    )
    t.start()
    time.sleep(0.01)

    # Trigger interruption while speaking
    interrupt = True
    t.join(timeout=1.0)

    assert not t.is_alive()
    assert provider.was_interrupted is True
    assert not provider.is_speaking()


def test_mock_tts_manual_stop():
    """Verify calling stop() halts active speech playback."""
    provider = MockTTSProvider()
    t = threading.Thread(target=lambda: provider.speak("Synthesizing audio output..."))
    t.start()
    time.sleep(0.01)

    provider.stop()
    t.join(timeout=1.0)

    assert not provider.is_speaking()
    assert provider.was_interrupted is True


def test_windows_sapi_tts_provider_fallback_and_interruption():
    """Verify Windows SAPI TTS provider handles rate, volume, voices, and chunked interruption."""
    provider = WindowsSapiTTSProvider(voice_name="default", rate=1.0, volume=0.8)
    assert provider.name == "windows_sapi"

    voices = provider.list_voices()
    assert len(voices) >= 1

    provider.set_speed(1.2)
    provider.set_volume(0.9)
    provider.set_output_device("Default Audio Endpoint")

    # Interruption test with callback
    interrupted = False
    provider.speak(
        "Protocol initialized. Systems nominal.",
        interrupt_check=lambda: True,  # Immediate interrupt
    )
    assert not provider.is_speaking()


def test_tts_factory_instantiation():
    """Verify TTS factory returns appropriate provider according to settings."""
    settings_mock = VoiceSettings(tts_engine="mock", rate=1.1, volume=0.9)
    provider_mock = create_tts_provider(settings_mock)
    assert isinstance(provider_mock, MockTTSProvider)

    settings_system = VoiceSettings(tts_engine="system", rate=1.0, volume=1.0)
    provider_system = create_tts_provider(settings_system)
    assert isinstance(provider_system, WindowsSapiTTSProvider)
