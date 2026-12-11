"""Tests for wake-word detection providers and factories."""

import pytest
from app.config.settings import WakeWordSettings
from app.voice.mock import MockAudioInput, MockWakeWordProvider
from app.voice.wakeword.provider import LightweightWakeWordProvider, create_wakeword_provider


def test_mock_wakeword_provider_lifecycle():
    """Verify mock wake-word provider start, stop, phrase, and sensitivity adjustments."""
    provider = MockWakeWordProvider(phrase="Hey JARVIS", sensitivity=0.7)
    assert provider.name == "mock_wakeword"
    assert provider.wake_phrase == "Hey JARVIS"
    assert provider.sensitivity == 0.7
    assert not provider.is_listening()

    wake_triggered = False

    def on_wake():
        nonlocal wake_triggered
        wake_triggered = True

    provider.start(on_wake)
    assert provider.is_listening()

    # Audio chunk without wake marker
    assert not provider.process_audio(b"random silent background audio")
    assert not wake_triggered

    # Audio chunk containing WAKE marker
    assert provider.process_audio(b"audio with WAKE keyword")
    assert wake_triggered

    # Test programmatic manual trigger
    wake_triggered = False
    provider.trigger_wake()
    assert wake_triggered

    # Sensitivity and phrase updates
    provider.set_phrase("OK JARVIS")
    assert provider.wake_phrase == "OK JARVIS"

    provider.set_sensitivity(1.5)  # Should clamp to 1.0
    assert provider.sensitivity == 1.0
    provider.set_sensitivity(-0.5)  # Should clamp to 0.0
    assert provider.sensitivity == 0.0

    provider.set_microphone("Mock USB Mic")
    assert provider._selected_mic == "Mock USB Mic"

    provider.stop()
    assert not provider.is_listening()


def test_lightweight_wakeword_provider_audio_detection():
    """Verify local lightweight wake-word detector with keyword and energy triggers."""
    audio_input = MockAudioInput()
    provider = LightweightWakeWordProvider(phrase="Hey JARVIS", sensitivity=0.8, audio_input=audio_input)
    assert provider.name == "lightweight_local"

    wakes = 0

    def on_wake():
        nonlocal wakes
        wakes += 1

    provider.start(on_wake)
    assert provider.is_listening()
    assert audio_input.is_active()

    # Keyword triggers
    assert provider.process_audio(b"speech containing HEY_JARVIS keyword")
    assert wakes == 1

    assert provider.process_audio(b"sample WAKE tone")
    assert wakes == 2

    # Loud energy burst trigger (high deviation from 128)
    loud_chunk = bytes([255] * 256)
    assert provider.process_audio(loud_chunk)
    assert wakes == 3

    # AudioInput streaming integration
    audio_input.push_chunk(b"streaming WAKE event")
    assert wakes == 4

    # Stop provider
    provider.stop()
    assert not provider.is_listening()
    assert not audio_input.is_active()


def test_wakeword_factory_instantiation():
    """Verify factory returns appropriate provider according to configuration."""
    mock_settings = WakeWordSettings(engine="mock", phrase="Jarvis", sensitivity=0.5)
    mock_provider = create_wakeword_provider(mock_settings)
    assert isinstance(mock_provider, MockWakeWordProvider)
    assert mock_provider.wake_phrase == "Jarvis"

    lw_settings = WakeWordSettings(engine="system", phrase="Hey JARVIS", sensitivity=0.6)
    lw_provider = create_wakeword_provider(lw_settings)
    assert isinstance(lw_provider, LightweightWakeWordProvider)
    assert lw_provider.wake_phrase == "Hey JARVIS"
