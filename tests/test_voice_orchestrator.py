"""Tests for the VoicePipelineOrchestrator, end-to-end voice loop, and speech interruption."""

import time
import pytest
from app.config.settings import Settings, VoiceSettings, WakeWordSettings
from app.voice.mock import (
    MockAudioInput,
    MockAudioOutput,
    MockWakeWordProvider,
    MockSTTProvider,
    MockTTSProvider,
)
from app.voice.orchestrator import VoicePipelineOrchestrator
from app.voice.states import VoiceState


@pytest.fixture
def voice_pipeline_setup():
    """Setup a deterministic voice pipeline with mock hardware and mock AI."""
    settings = Settings(
        voice=VoiceSettings(enabled=True, tts_engine="mock", stt_engine="mock"),
        wakeword=WakeWordSettings(enabled=True, engine="mock", phrase="Hey JARVIS"),
    )
    audio_input = MockAudioInput()
    audio_output = MockAudioOutput()
    wakeword = MockWakeWordProvider(phrase="Hey JARVIS")
    stt = MockSTTProvider(default_text="What is the weather today?")
    tts = MockTTSProvider()

    def mock_ai_handler(prompt: str) -> str:
        return f"AI Answer for: {prompt}"

    orchestrator = VoicePipelineOrchestrator(
        settings=settings,
        audio_input=audio_input,
        audio_output=audio_output,
        wakeword_provider=wakeword,
        stt_provider=stt,
        tts_provider=tts,
        ai_handler=mock_ai_handler,
    )

    return {
        "orchestrator": orchestrator,
        "wakeword": wakeword,
        "stt": stt,
        "tts": tts,
        "audio_input": audio_input,
        "audio_output": audio_output,
    }


def test_voice_orchestrator_full_pipeline_flow(voice_pipeline_setup):
    """Verify complete voice pipeline: Wake -> Listen -> STT -> AI -> TTS -> Standby."""
    setup = voice_pipeline_setup
    orchestrator = setup["orchestrator"]
    wakeword = setup["wakeword"]
    tts = setup["tts"]

    state_history = []
    orchestrator.add_state_listener(lambda s: state_history.append(s))

    # 1. Start pipeline -> transitions to LISTENING_FOR_WAKEWORD
    orchestrator.start()
    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert wakeword.is_listening()
    assert orchestrator.privacy_monitor.is_wake_detection_active is True

    # 2. Simulate "Hey JARVIS" wake detection
    wakeword.trigger_wake()

    # Wait for background worker thread to execute through to completion
    timeout = time.time() + 3.0
    while orchestrator.state != VoiceState.LISTENING_FOR_WAKEWORD and time.time() < timeout:
        time.sleep(0.05)

    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert wakeword.is_listening()

    # Verify state transitions occurred in correct sequence
    expected_sequence = [
        VoiceState.LISTENING_FOR_WAKEWORD,
        VoiceState.LISTENING,
        VoiceState.PROCESSING,
        VoiceState.SPEAKING,
        VoiceState.LISTENING_FOR_WAKEWORD,
    ]
    assert state_history == expected_sequence

    # Verify AI response was synthesized by TTS
    assert len(tts.spoken_texts) == 1
    assert "AI Answer for: What is the weather today?" in tts.spoken_texts[0]

    orchestrator.stop()
    assert orchestrator.state == VoiceState.IDLE


def test_voice_orchestrator_speech_interruption(voice_pipeline_setup):
    """Verify user can immediately interrupt ongoing speech vocalization."""
    setup = voice_pipeline_setup
    orchestrator = setup["orchestrator"]
    wakeword = setup["wakeword"]
    tts = setup["tts"]

    orchestrator.start()
    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD

    # Trigger wake-word to initiate processing
    wakeword.trigger_wake()

    # Wait until speech starts
    timeout = time.time() + 2.0
    while orchestrator.state != VoiceState.SPEAKING and time.time() < timeout:
        time.sleep(0.02)

    assert orchestrator.state == VoiceState.SPEAKING
    assert orchestrator.privacy_monitor.is_speaking is True

    # Interrupt speech immediately
    orchestrator.interrupt_speech()

    # Wait for orchestrator to return to standby
    timeout = time.time() + 2.0
    while orchestrator.state != VoiceState.LISTENING_FOR_WAKEWORD and time.time() < timeout:
        time.sleep(0.02)

    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert tts.was_interrupted is True

    orchestrator.stop()


def test_voice_orchestrator_error_handling_and_recovery(voice_pipeline_setup):
    """Verify orchestrator transitions to ERROR on failure and recovers back to listening."""
    setup = voice_pipeline_setup
    orchestrator = setup["orchestrator"]
    wakeword = setup["wakeword"]
    stt = setup["stt"]

    state_history = []
    orchestrator.add_state_listener(lambda s: state_history.append(s))

    orchestrator.start()
    stt.should_fail = True  # Inject failure into STT provider

    # Trigger wake event
    wakeword.trigger_wake()

    # Wait for ERROR state and subsequent auto-recovery
    timeout = time.time() + 4.0
    while orchestrator.state != VoiceState.LISTENING_FOR_WAKEWORD and time.time() < timeout:
        time.sleep(0.05)

    assert VoiceState.ERROR in state_history
    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD

    orchestrator.stop()


def test_voice_orchestrator_pause_and_resume(voice_pipeline_setup):
    """Verify pause stops wake listener and resume restores it."""
    setup = voice_pipeline_setup
    orchestrator = setup["orchestrator"]
    wakeword = setup["wakeword"]

    orchestrator.start()
    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert wakeword.is_listening()

    orchestrator.pause()
    assert orchestrator.state == VoiceState.PAUSED
    assert not wakeword.is_listening()

    orchestrator.resume()
    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert wakeword.is_listening()

    orchestrator.stop()
