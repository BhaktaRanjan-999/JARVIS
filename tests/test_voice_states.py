"""Tests for VoiceState enum, UI display mappings, and PrivacyMonitor."""

import pytest
from app.config.settings import VoiceSettings
from app.voice.privacy import PrivacyMonitor
from app.voice.states import VoiceState


def test_voice_states_enum_values():
    """Verify all required voice states exist."""
    expected_states = {
        "IDLE",
        "LISTENING_FOR_WAKEWORD",
        "LISTENING",
        "PROCESSING",
        "SPEAKING",
        "ERROR",
        "PAUSED",
    }
    actual_states = {state.name for state in VoiceState}
    assert expected_states == actual_states


def test_voice_state_display_names():
    """Verify user-friendly UI display strings for all states."""
    assert VoiceState.IDLE.display_name() == "Standby"
    assert "Hey JARVIS" in VoiceState.LISTENING_FOR_WAKEWORD.display_name()
    assert "Listening" in VoiceState.LISTENING.display_name()
    assert "Processing" in VoiceState.PROCESSING.display_name()
    assert "Speaking" in VoiceState.SPEAKING.display_name()
    assert "Error" in VoiceState.ERROR.display_name()
    assert "Paused" in VoiceState.PAUSED.display_name()


def test_privacy_monitor_defaults():
    """Verify default privacy state shows inactive capture and non-persisted recording."""
    settings = VoiceSettings(record_conversations=False)
    monitor = PrivacyMonitor(settings)

    status = monitor.get_status()
    assert status["wake_word_active"] is False
    assert status["recording_speech"] is False
    assert status["speaking_active"] is False
    assert status["recording_persisted"] is False


def test_privacy_monitor_state_updates_and_listeners():
    """Verify PrivacyMonitor broadcasts changes accurately to registered listeners."""
    settings = VoiceSettings(record_conversations=True)
    monitor = PrivacyMonitor(settings)

    events = []
    monitor.add_listener(lambda s: events.append(dict(s)))

    # 1. Update wake word active
    monitor.update_status(wake_word_active=True)
    assert monitor.is_wake_detection_active is True
    assert len(events) == 1
    assert events[-1]["wake_word_active"] is True
    assert events[-1]["recording_persisted"] is True

    # 2. Update recording speech active
    monitor.update_status(wake_word_active=False, recording_speech=True)
    assert monitor.is_actively_recording_speech is True
    assert len(events) == 2
    assert events[-1]["wake_word_active"] is False
    assert events[-1]["recording_speech"] is True

    # 3. Update speaking active
    monitor.update_status(recording_speech=False, speaking_active=True)
    assert monitor.is_speaking is True
    assert len(events) == 3
    assert events[-1]["speaking_active"] is True
