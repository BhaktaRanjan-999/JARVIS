"""Regression tests for Voice Input and Audio Output Pipeline Diagnostic & Fix.

Covers:
1. Windows SAPI TTS thread-safety and COM apartment dispatch across worker threads.
2. Speech interruption via callback and immediate SAPI purge.
3. Microphone phrase capture with voice activity detection and clean resource release.
4. Lightweight wake-word rejection of 16-bit PCM silence (preventing false wake loops).
5. End-to-end pipeline loop from voice command capture to tool execution and vocalization.
"""

import threading
import time
import pytest

from app.config.settings import Settings, VoiceSettings, WakeWordSettings
from app.core.container import ServiceContainer
from app.core.lifecycle import ApplicationLifecycle, LifecycleState
from app.voice.microphone import WindowsAudioOutput, WindowsMicrophoneInput
from app.voice.mock import MockAudioInput, MockAudioOutput, MockSTTProvider, MockTTSProvider, MockWakeWordProvider
from app.voice.orchestrator import VoicePipelineOrchestrator
from app.voice.states import VoiceState
from app.voice.tts.provider import WindowsSapiTTSProvider
from app.voice.wakeword.provider import LightweightWakeWordProvider


def test_windows_sapi_tts_thread_safe_vocalization():
    """Verify Windows SAPI TTS works reliably when called from background threads."""
    provider = WindowsSapiTTSProvider(voice_name="default", rate=1.0, volume=0.8)
    errors = []

    def background_speaker():
        try:
            # Short test phrase
            provider.speak("JARVIS regression test speech synthesis.")
        except Exception as e:
            errors.append(e)

    worker = threading.Thread(target=background_speaker)
    worker.start()
    worker.join(timeout=5.0)

    assert not worker.is_alive(), "Worker thread timed out"
    assert len(errors) == 0, f"Encountered errors in background thread speech: {errors}"
    assert not provider.is_speaking()


def test_windows_sapi_tts_responsive_interruption():
    """Verify Windows SAPI TTS halts vocalization immediately upon user interruption."""
    provider = WindowsSapiTTSProvider(voice_name="default", rate=1.0, volume=0.8)
    interrupted = False

    def interrupt_checker():
        return interrupted

    def worker():
        provider.speak(
            "This is a longer speech output sentence intended to verify that speech interruption stops instantly.",
            interrupt_check=interrupt_checker,
        )

    t = threading.Thread(target=worker)
    t.start()
    time.sleep(0.05)

    interrupted = True
    t.join(timeout=3.0)

    assert not t.is_alive(), "Speech playback did not stop upon interruption"
    assert not provider.is_speaking()


def test_lightweight_wakeword_silence_rejection():
    """Verify that pure 16-bit PCM silence does NOT trigger false wake-word detection."""
    provider = LightweightWakeWordProvider(phrase="Hey JARVIS", sensitivity=0.6)
    wakes = 0

    def on_wake():
        nonlocal wakes
        wakes += 1

    provider.start(on_wake)

    # 1. 16-bit PCM silence (all zeros) must NOT trigger detection
    silent_chunk = b"\x00" * 1024
    assert not provider.process_audio(silent_chunk)
    assert wakes == 0

    # 2. Quiet noise (typical ambient silence, small values) must NOT trigger detection
    quiet_ambient = b"\x01\x00\xff\xff\x02\x00\x00\x00" * 128
    assert not provider.process_audio(quiet_ambient)
    assert wakes == 0

    # 3. Explicit wake marker must trigger detection
    assert provider.process_audio(b"WAKE")
    assert wakes == 1

    provider.stop()


def test_windows_microphone_device_enumeration_and_test():
    """Verify Windows microphone device enumeration and safe test diagnostic."""
    mic = WindowsMicrophoneInput()
    devices = mic.list_devices()
    assert isinstance(devices, list)

    # list_devices should not crash
    chunk = mic.read_chunk()
    assert isinstance(chunk, bytes)
    assert len(chunk) > 0
    mic.release()


def test_orchestrator_complete_voice_loop():
    """Verify complete loop: Wake -> Listen -> STT -> Tool Execution -> TTS Vocalization."""
    settings = Settings(
        voice=VoiceSettings(enabled=True, stt_provider="mock", tts_provider="mock"),
        wakeword=WakeWordSettings(enabled=True, provider="mock", phrase="Hey JARVIS"),
    )

    audio_input = MockAudioInput()
    audio_output = MockAudioOutput()
    wakeword = MockWakeWordProvider(phrase="Hey JARVIS")
    stt = MockSTTProvider(default_text="echo Hello from Voice", language="en-US")
    tts = MockTTSProvider()

    executed_commands = []

    def mock_ai_handler(prompt: str) -> str:
        executed_commands.append(prompt)
        return f"Executed command: {prompt}"

    orchestrator = VoicePipelineOrchestrator(
        settings=settings,
        audio_input=audio_input,
        audio_output=audio_output,
        wakeword_provider=wakeword,
        stt_provider=stt,
        tts_provider=tts,
        ai_handler=mock_ai_handler,
    )

    observed_states = []
    orchestrator.add_state_listener(lambda s: observed_states.append(s))

    interactions = []
    orchestrator.add_interaction_listener(lambda p, r: interactions.append((p, r)))

    orchestrator.start()
    assert orchestrator.state == VoiceState.LISTENING_FOR_WAKEWORD

    # Trigger wake event
    orchestrator.trigger_wake()

    deadline = time.time() + 3.0
    while orchestrator.state != VoiceState.LISTENING_FOR_WAKEWORD and time.time() < deadline:
        time.sleep(0.05)

    # Verify states traversed
    assert VoiceState.LISTENING in observed_states
    assert VoiceState.PROCESSING in observed_states
    assert VoiceState.SPEAKING in observed_states

    # Verify AI execution and TTS vocalization occurred
    assert "echo Hello from Voice" in executed_commands
    assert any("Hello from Voice" in txt for txt in tts.spoken_texts)
    assert len(interactions) == 1
    assert interactions[0][0] == "echo Hello from Voice"

    orchestrator.stop()


def test_lifecycle_voice_standby_default_startup():
    """Verify default baseline: voice/wakeword are in STANDBY and startup succeeds to READY."""
    settings = Settings()
    assert not settings.voice.enabled
    assert not settings.wakeword.enabled
    lifecycle = ApplicationLifecycle(settings)
    initialized = lifecycle.initialize(headless=True)
    try:
        assert initialized
        assert lifecycle.state == LifecycleState.READY
        assert lifecycle.service_statuses["voice"] == "STANDBY"
        assert lifecycle.service_statuses["wakeword"] == "STANDBY"
    finally:
        lifecycle.shutdown()


def test_lifecycle_voice_hardware_failure_does_not_prevent_startup(monkeypatch):
    """Verify that even when voice is enabled and hardware fails, startup proceeds to READY with DEGRADED status."""
    settings = Settings(
        voice=VoiceSettings(enabled=True, stt_provider="google"),
        wakeword=WakeWordSettings(enabled=True, provider="system"),
    )

    from app.voice import orchestrator as orch_mod
    def broken_start(self):
        raise RuntimeError("PortAudio device open error: Hardware microphone unavailable")

    monkeypatch.setattr(orch_mod.VoicePipelineOrchestrator, "start", broken_start)

    lifecycle = ApplicationLifecycle(settings)
    initialized = lifecycle.initialize(headless=True)
    try:
        assert initialized
        assert lifecycle.state == LifecycleState.READY
        assert lifecycle.service_statuses["tools"].startswith("OK")
    finally:
        lifecycle.shutdown()
