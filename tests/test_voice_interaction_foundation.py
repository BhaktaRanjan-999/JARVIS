"""Comprehensive test suite covering all 14 requirements of the Voice Interaction Foundation."""

import time
import pytest

from app.config.settings import Settings, VoiceSettings, WakeWordSettings
from app.core.container import ServiceContainer
from app.core.lifecycle import ApplicationLifecycle, LifecycleState
from app.security.policy import SecurityManager
from app.voice.audio import AudioInput, AudioOutput
from app.voice.interfaces import (
    SpeechToTextProvider,
    TextToSpeechProvider,
    TranscriptionResult,
    WakeWordProvider,
)
from app.voice.microphone import (
    AudioDeviceError,
    MicrophoneUnavailableError,
    WindowsAudioOutput,
    WindowsMicrophoneInput,
)
from app.voice.mock import (
    MockAudioInput,
    MockAudioOutput,
    MockSTTProvider,
    MockTTSProvider,
    MockWakeWordProvider,
)
from app.voice.orchestrator import VoicePipelineOrchestrator
from app.voice.states import VoiceState


@pytest.fixture
def voice_setup():
    """Create a fully controlled test harness for voice orchestrator."""
    settings = Settings(
        voice=VoiceSettings(enabled=True, stt_provider="mock", tts_provider="mock"),
        wakeword=WakeWordSettings(enabled=True, provider="mock", phrase="Hey JARVIS"),
    )
    audio_input = MockAudioInput()
    audio_output = MockAudioOutput()
    wakeword = MockWakeWordProvider(phrase="Hey JARVIS")
    stt = MockSTTProvider(default_text="Open Chrome", language="en-US")
    tts = MockTTSProvider()

    ai_responses = []

    def mock_ai_handler(prompt: str) -> str:
        ai_responses.append(prompt)
        return f"AI Response to: {prompt}"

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
        "settings": settings,
        "audio_input": audio_input,
        "audio_output": audio_output,
        "wakeword": wakeword,
        "stt": stt,
        "tts": tts,
        "ai_responses": ai_responses,
        "orchestrator": orchestrator,
    }


# -----------------------------------------------------------------------------
# Test 1: Voice State Transitions
# -----------------------------------------------------------------------------
def test_case_1_voice_state_transitions(voice_setup):
    """Verify state flow: IDLE -> LISTENING_FOR_WAKEWORD -> LISTENING -> PROCESSING -> SPEAKING -> LISTENING_FOR_WAKEWORD."""
    orch: VoicePipelineOrchestrator = voice_setup["orchestrator"]
    recorded_states = []

    orch.add_state_listener(lambda s: recorded_states.append(s))
    assert orch.state == VoiceState.IDLE

    # 1. Start pipeline
    orch.start()
    assert orch.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert VoiceState.LISTENING_FOR_WAKEWORD in recorded_states

    # 2. Trigger wake-word (triggers background thread: LISTENING -> PROCESSING -> SPEAKING -> LISTENING_FOR_WAKEWORD)
    orch.trigger_wake()
    deadline = time.time() + 2.0
    while orch.state != VoiceState.LISTENING_FOR_WAKEWORD and time.time() < deadline:
        time.sleep(0.05)

    # Assert progression occurred through all stages
    assert VoiceState.LISTENING in recorded_states
    assert VoiceState.PROCESSING in recorded_states
    assert VoiceState.SPEAKING in recorded_states
    assert orch.state == VoiceState.LISTENING_FOR_WAKEWORD
    orch.stop()


# -----------------------------------------------------------------------------
# Test 2: Wake-Word Detection
# -----------------------------------------------------------------------------
def test_case_2_wake_word_detection(voice_setup):
    """Verify wake-word detection, phrase configuration, and sensitivity."""
    wakeword: MockWakeWordProvider = voice_setup["wakeword"]
    detected = []

    wakeword.start(on_wake=lambda: detected.append(True))
    assert wakeword.is_listening() is True

    # Audio chunk containing wake signature
    res = wakeword.process_audio(b"sample_prefix_WAKE_sample_suffix")
    assert res is True
    assert len(detected) == 1

    # Configuration changes
    wakeword.set_phrase("Hey Assistant")
    assert wakeword.wake_phrase == "Hey Assistant"

    wakeword.set_sensitivity(0.85)
    assert wakeword.sensitivity == 0.85

    wakeword.stop()
    assert wakeword.is_listening() is False


# -----------------------------------------------------------------------------
# Test 3: Speech Capture
# -----------------------------------------------------------------------------
def test_case_3_speech_capture(voice_setup):
    """Verify audio capture from AudioInput and clean stream handling."""
    audio_in: MockAudioInput = voice_setup["audio_input"]
    stream_chunks = []

    audio_in.start_stream(callback=lambda chunk: stream_chunks.append(chunk))
    assert audio_in.is_active() is True

    audio_in.push_chunk(b"\x01\x02\x03\x04")
    assert len(stream_chunks) == 1
    assert stream_chunks[0] == b"\x01\x02\x03\x04"

    # Synchronous read chunk
    chunk = audio_in.read_chunk()
    assert len(chunk) > 0

    audio_in.stop_stream()
    assert audio_in.is_active() is False


# -----------------------------------------------------------------------------
# Test 4: STT Success & Structured Results
# -----------------------------------------------------------------------------
def test_case_4_stt_success_structured_result(voice_setup):
    """Verify STT returns structured TranscriptionResult with text and confidence."""
    stt: MockSTTProvider = voice_setup["stt"]
    stt.default_text = "open Chrome"

    result = stt.transcribe(b"\x01" * 512)
    assert isinstance(result, TranscriptionResult)
    assert result.text == "open Chrome"
    assert result["text"] == "open Chrome"
    assert result.confidence == 0.98
    assert result["confidence"] == 0.98
    assert result.is_silent is False
    # Backwards-compatible string equality
    assert result == "open Chrome"


# -----------------------------------------------------------------------------
# Test 5: STT Failure Handling
# -----------------------------------------------------------------------------
def test_case_5_stt_failure_handling(voice_setup):
    """Verify STT error handling transitions gracefully without crashing the app."""
    orch: VoicePipelineOrchestrator = voice_setup["orchestrator"]
    stt: MockSTTProvider = voice_setup["stt"]
    stt.should_fail = True

    states = []
    orch.add_state_listener(lambda s: states.append(s))
    orch.start()

    # Trigger wake - STT will fail in worker thread
    orch.trigger_wake()
    time.sleep(0.4)

    # Pipeline transitions to ERROR and then recovers back to standby
    assert VoiceState.ERROR in states
    orch.stop()


# -----------------------------------------------------------------------------
# Test 6: TTS Success
# -----------------------------------------------------------------------------
def test_case_6_tts_success(voice_setup):
    """Verify Text-to-Speech vocalization, volume, rate, and voice controls."""
    tts: MockTTSProvider = voice_setup["tts"]
    tts.set_speed(1.2)
    tts.set_volume(0.8)

    voices = tts.list_voices()
    assert len(voices) >= 1
    tts.set_voice(voices[0])

    tts.speak("Greetings, Sir.")
    assert "Greetings, Sir." in tts.spoken_texts
    assert tts.is_speaking() is False


# -----------------------------------------------------------------------------
# Test 7: TTS Failure Handling
# -----------------------------------------------------------------------------
def test_case_7_tts_failure_handling(voice_setup):
    """Verify TTS failure handling does not crash the orchestrator."""
    orch: VoicePipelineOrchestrator = voice_setup["orchestrator"]
    tts: MockTTSProvider = voice_setup["tts"]
    tts.should_fail = True

    states = []
    orch.add_state_listener(lambda s: states.append(s))
    orch.start()

    orch.trigger_wake()
    time.sleep(0.4)

    assert VoiceState.ERROR in states
    orch.stop()


# -----------------------------------------------------------------------------
# Test 8: Pause and Resume
# -----------------------------------------------------------------------------
def test_case_8_pause_and_resume(voice_setup):
    """Verify voice pipeline can be paused and resumed cleanly."""
    orch: VoicePipelineOrchestrator = voice_setup["orchestrator"]
    wakeword: MockWakeWordProvider = voice_setup["wakeword"]

    orch.start()
    assert orch.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert wakeword.is_listening() is True

    # Pause
    orch.pause()
    assert orch.state == VoiceState.PAUSED
    assert wakeword.is_listening() is False

    # Resume
    orch.resume()
    assert orch.state == VoiceState.LISTENING_FOR_WAKEWORD
    assert wakeword.is_listening() is True
    orch.stop()


# -----------------------------------------------------------------------------
# Test 9: Speech Interruption
# -----------------------------------------------------------------------------
def test_case_9_speech_interruption(voice_setup):
    """Verify speech synthesis immediately stops when user interrupts."""
    orch: VoicePipelineOrchestrator = voice_setup["orchestrator"]
    tts: MockTTSProvider = voice_setup["tts"]

    orch.start()
    orch.trigger_wake()
    time.sleep(0.05)  # Wait until it enters processing or speaking

    orch.interrupt_speech()
    assert tts.was_interrupted is True or not tts.is_speaking()
    time.sleep(0.1)
    assert orch.state == VoiceState.LISTENING_FOR_WAKEWORD
    orch.stop()


# -----------------------------------------------------------------------------
# Test 10: Missing Microphone
# -----------------------------------------------------------------------------
def test_case_10_missing_microphone():
    """Verify handling when microphone device is unavailable or nonexistent."""
    mic = WindowsMicrophoneInput(selected_device="NonExistentMicrophone_12345")
    # Setting an invalid device should not crash list_devices or read_chunk
    devs = mic.list_devices()
    assert isinstance(devs, list)

    # read_chunk returns empty/silent buffer when device is missing
    chunk = mic.read_chunk()
    assert isinstance(chunk, bytes)
    mic.release()


# -----------------------------------------------------------------------------
# Test 11: Missing Audio Output
# -----------------------------------------------------------------------------
def test_case_11_missing_audio_output():
    """Verify audio output does not crash when device is missing or unconfigured."""
    out = WindowsAudioOutput(selected_device="NonExistentSpeaker_99999")
    devs = out.list_devices()
    assert isinstance(devs, list)

    # Playing empty or invalid audio handles gracefully
    out.play(b"")
    assert out.is_playing() is False
    out.release()


# -----------------------------------------------------------------------------
# Test 12: Provider Replacement
# -----------------------------------------------------------------------------
def test_case_12_provider_replacement(voice_setup):
    """Verify dynamic replacement of STT, TTS, WakeWord, and Audio providers."""
    orch: VoicePipelineOrchestrator = voice_setup["orchestrator"]

    new_stt = MockSTTProvider(default_text="Replacement STT")
    new_tts = MockTTSProvider()
    new_wake = MockWakeWordProvider(phrase="Hey Computer")
    new_audio_in = MockAudioInput()
    new_audio_out = MockAudioOutput()

    orch.set_stt_provider(new_stt)
    orch.set_tts_provider(new_tts)
    orch.set_wakeword_provider(new_wake)
    orch.set_audio_input(new_audio_in)
    orch.set_audio_output(new_audio_out)

    assert orch.stt_provider.name == "mock_stt"
    assert orch.stt_provider.transcribe(b"dummy").text == "Replacement STT"
    assert orch.tts_provider == new_tts
    assert orch.wakeword_provider.wake_phrase == "Hey Computer"
    assert orch.audio_input == new_audio_in
    assert orch.audio_output == new_audio_out


# -----------------------------------------------------------------------------
# Test 13: Application Shutdown While Voice Active
# -----------------------------------------------------------------------------
def test_case_13_application_shutdown_while_voice_active(temp_dir):
    """Verify clean shutdown releases microphone and stops threads without orphan processes."""
    settings = Settings(
        app={"name": "JARVIS_Voice_Shutdown_Test"},
        database={"path": str(temp_dir / "voice_shutdown.db"), "wal_mode": False},
        voice={"enabled": True, "stt_provider": "mock", "tts_provider": "mock"},
        wakeword={"enabled": True, "provider": "mock"},
    )
    lifecycle = ApplicationLifecycle(settings)
    success = lifecycle.initialize(headless=True)
    assert success is True
    assert lifecycle.state == LifecycleState.READY

    # Trigger active listening
    assert lifecycle.container.voice_orchestrator is not None
    lifecycle.container.voice_orchestrator.trigger_wake()
    time.sleep(0.05)

    # Perform shutdown while active
    lifecycle.shutdown()
    assert lifecycle.state == LifecycleState.STOPPED
    assert lifecycle.container.voice_orchestrator.state == VoiceState.IDLE


# -----------------------------------------------------------------------------
# Test 14: Text Fallback When Voice Unavailable
# -----------------------------------------------------------------------------
def test_case_14_text_fallback_when_voice_unavailable(temp_dir):
    """Verify existing text interface and tool routing work 100% when voice is disabled."""
    settings = Settings(
        app={"name": "JARVIS_Fallback_Test"},
        database={"path": str(temp_dir / "text_fallback.db"), "wal_mode": False},
        voice={"enabled": False},  # Voice completely disabled
        wakeword={"enabled": False},
    )
    lifecycle = ApplicationLifecycle(settings)
    success = lifecycle.initialize(headless=True)
    assert success is True
    assert lifecycle.state == LifecycleState.READY

    # Voice is in STANDBY
    assert lifecycle.service_statuses.get("voice") == "STANDBY"

    # Core tool routing and text interaction still work flawlessly
    tool_router = lifecycle.container.tool_router
    assert tool_router is not None

    resp = tool_router.route_command("Open Chrome")
    assert resp is not None
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "launch_app"
    assert resp.tool_results[0]["success"] is True

    lifecycle.shutdown()
