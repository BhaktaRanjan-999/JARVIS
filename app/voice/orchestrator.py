"""Voice pipeline orchestrator for JARVIS.

Coordinates the end-to-end voice interaction flow:
"Hey JARVIS" -> Wake -> Listen -> Speech-to-text -> AI processing -> Text-to-speech -> Return to waiting.
"""

import threading
import time
from typing import Callable, List, Optional
from app.config.settings import Settings
from app.logging import get_logger
from app.voice.audio import AudioInput, AudioOutput
from app.voice.interfaces import WakeWordProvider, SpeechToTextProvider, TextToSpeechProvider
from app.voice.mock import (
    MockAudioInput,
    MockAudioOutput,
    MockWakeWordProvider,
    MockSTTProvider,
    MockTTSProvider,
)
from app.voice.microphone import WindowsAudioOutput, WindowsMicrophoneInput
from app.voice.privacy import PrivacyMonitor
from app.voice.states import VoiceState
from app.voice.stt.provider import create_stt_provider
from app.voice.tts.provider import create_tts_provider
from app.voice.wakeword.provider import create_wakeword_provider

logger = get_logger("voice.orchestrator")


class VoicePipelineOrchestrator:
    """Manages voice state transitions, hardware I/O, speech recognition, and synthesis."""

    def __init__(
        self,
        settings: Settings,
        audio_input: Optional[AudioInput] = None,
        audio_output: Optional[AudioOutput] = None,
        wakeword_provider: Optional[WakeWordProvider] = None,
        stt_provider: Optional[SpeechToTextProvider] = None,
        tts_provider: Optional[TextToSpeechProvider] = None,
        ai_handler: Optional[Callable[[str], str]] = None,
    ):
        self.settings = settings
        self.privacy_monitor = PrivacyMonitor(settings.voice)
        self._state = VoiceState.IDLE
        self._state_lock = threading.RLock()
        self._state_listeners: List[Callable[[VoiceState], None]] = []
        self._interaction_listeners: List[Callable[[str, str], None]] = []

        # Replaceable providers
        if audio_input is None:
            engine = (getattr(settings.voice, "stt_provider", None) or settings.voice.stt_engine).lower()
            if engine not in ("mock", "test"):
                try:
                    self._audio_input = WindowsMicrophoneInput(
                        selected_device=getattr(settings.voice, "microphone_device", None) or settings.voice.input_device
                    )
                except Exception as e:
                    logger.warning(f"Could not initialize Windows microphone: {e}. Falling back to MockAudioInput.")
                    self._audio_input = MockAudioInput()
            else:
                self._audio_input = MockAudioInput()
        else:
            self._audio_input = audio_input

        if audio_output is None:
            engine = (getattr(settings.voice, "tts_provider", None) or settings.voice.tts_engine).lower()
            if engine not in ("mock", "test"):
                try:
                    self._audio_output = WindowsAudioOutput(
                        selected_device=getattr(settings.voice, "audio_output_device", None) or settings.voice.output_device
                    )
                except Exception as e:
                    logger.warning(f"Could not initialize Windows audio output: {e}. Falling back to MockAudioOutput.")
                    self._audio_output = MockAudioOutput()
            else:
                self._audio_output = MockAudioOutput()
        else:
            self._audio_output = audio_output

        self._wakeword_provider = wakeword_provider or create_wakeword_provider(
            settings.wakeword, audio_input=self._audio_input
        )
        self._stt_provider = stt_provider or create_stt_provider(settings.voice)
        self._tts_provider = tts_provider or create_tts_provider(settings.voice)
        self._ai_handler = ai_handler

        # Pipeline runtime state
        self._is_running = False
        self._interrupt_event = threading.Event()
        self._recorded_audio_buffer = bytearray()
        self._active_worker: Optional[threading.Thread] = None

    # -------------------------------------------------------------------------
    # State Management & Listeners
    # -------------------------------------------------------------------------

    @property
    def state(self) -> VoiceState:
        with self._state_lock:
            return self._state

    def add_state_listener(self, callback: Callable[[VoiceState], None]) -> None:
        """Register a callback for voice state transitions."""
        self._state_listeners.append(callback)

    def add_interaction_listener(self, callback: Callable[[str, str], None]) -> None:
        """Register a callback invoked when voice interaction completes with (prompt, response)."""
        self._interaction_listeners.append(callback)

    def _set_state(self, new_state: VoiceState) -> None:
        with self._state_lock:
            if self._state == new_state:
                return
            old_state = self._state
            self._state = new_state

        logger.info(
            f"Voice state: {old_state.name} -> {new_state.name} ('{new_state.display_name()}')",
            event="voice_state_changed",
        )

        # Update privacy monitor flags
        self.privacy_monitor.update_status(
            wake_word_active=(new_state == VoiceState.LISTENING_FOR_WAKEWORD),
            recording_speech=(new_state == VoiceState.LISTENING),
            speaking_active=(new_state == VoiceState.SPEAKING),
        )

        # Notify UI and external listeners
        for listener in self._state_listeners:
            try:
                listener(new_state)
            except Exception as e:
                logger.error(f"Error notifying voice state listener: {e}", event="listener_error")

    # -------------------------------------------------------------------------
    # Provider Accessors and Dynamic Swapping
    # -------------------------------------------------------------------------

    @property
    def audio_input(self) -> AudioInput:
        return self._audio_input

    @property
    def audio_output(self) -> AudioOutput:
        return self._audio_output

    @property
    def wakeword_provider(self) -> WakeWordProvider:
        return self._wakeword_provider

    @property
    def stt_provider(self) -> SpeechToTextProvider:
        return self._stt_provider

    @property
    def tts_provider(self) -> TextToSpeechProvider:
        return self._tts_provider

    def set_audio_input(self, audio_input: AudioInput) -> None:
        logger.info(f"Swapping AudioInput provider to {type(audio_input).__name__}", event="swap_audio_input")
        self._audio_input = audio_input

    def set_audio_output(self, audio_output: AudioOutput) -> None:
        logger.info(f"Swapping AudioOutput provider to {type(audio_output).__name__}", event="swap_audio_output")
        self._audio_output = audio_output

    def set_wakeword_provider(self, provider: WakeWordProvider) -> None:
        logger.info(f"Swapping WakeWord provider to {provider.name}", event="swap_wakeword")
        was_listening = self._wakeword_provider.is_listening()
        if was_listening:
            self._wakeword_provider.stop()
        self._wakeword_provider = provider
        if was_listening and self._state == VoiceState.LISTENING_FOR_WAKEWORD:
            self._wakeword_provider.start(on_wake=self._on_wake_detected)

    def set_stt_provider(self, provider: SpeechToTextProvider) -> None:
        logger.info(f"Swapping STT provider to {provider.name}", event="swap_stt")
        self._stt_provider = provider

    def set_tts_provider(self, provider: TextToSpeechProvider) -> None:
        logger.info(f"Swapping TTS provider to {provider.name}", event="swap_tts")
        self._tts_provider = provider

    def set_ai_handler(self, handler: Callable[[str], str]) -> None:
        self._ai_handler = handler

    # -------------------------------------------------------------------------
    # Lifecycle Controls (Start, Pause, Resume, Stop)
    # -------------------------------------------------------------------------

    def start(self) -> None:
        """Initialize and begin voice orchestration."""
        with self._state_lock:
            if self._is_running:
                return
            self._is_running = True

        if self.settings.voice.enabled and self.settings.wakeword.enabled:
            self._start_listening_for_wakeword()
        else:
            self._set_state(VoiceState.IDLE)
            logger.info("Voice orchestrator started in IDLE mode (wake-word disabled in config).")

    def stop(self) -> None:
        """Halt voice orchestrator completely and release audio resources."""
        self._is_running = False
        self.interrupt_speech()
        if self._active_worker and self._active_worker.is_alive():
            self._active_worker.join(timeout=1.0)
            self._active_worker = None
        if self._wakeword_provider and self._wakeword_provider.is_listening():
            self._wakeword_provider.stop()
        if hasattr(self._audio_input, "release"):
            self._audio_input.release()
        elif hasattr(self._audio_input, "stop_stream"):
            self._audio_input.stop_stream()
        if hasattr(self._audio_output, "release"):
            self._audio_output.release()
        self._set_state(VoiceState.IDLE)
        logger.info("Voice orchestrator stopped.", event="voice_stopped")

    def test_microphone(self) -> dict:
        """Test audio capture device and report status."""
        try:
            devs = self._audio_input.list_devices() if self._audio_input else []
            chunk = self._audio_input.read_chunk() if self._audio_input else b""
            has_signal = any(b != 0 for b in chunk)
            return {
                "success": True,
                "devices_found": len(devs),
                "device_list": devs,
                "bytes_read": len(chunk),
                "has_signal": has_signal,
            }
        except Exception as e:
            logger.error(f"Microphone test failed: {e}", event="mic_test_failed")
            return {"success": False, "error": str(e)}

    def test_speaker(self) -> dict:
        """Test audio playback and speech vocalization."""
        try:
            test_phrase = "JARVIS audio output diagnostics verified."
            if self._tts_provider:
                self._tts_provider.speak(test_phrase)
                return {"success": True, "phrase": test_phrase}
            return {"success": False, "error": "No TTS provider available."}
        except Exception as e:
            logger.error(f"Speaker test failed: {e}", event="speaker_test_failed")
            return {"success": False, "error": str(e)}

    def pause(self) -> None:
        """Pause voice pipeline (suspends wake-word and input)."""
        self.interrupt_speech()
        if self._wakeword_provider and self._wakeword_provider.is_listening():
            self._wakeword_provider.stop()
        self._set_state(VoiceState.PAUSED)
        logger.info("Voice pipeline paused by user.", event="voice_paused")

    def resume(self) -> None:
        """Resume voice pipeline back to wake-word detection."""
        if not self._is_running:
            self._is_running = True
        self._start_listening_for_wakeword()
        logger.info("Voice pipeline resumed.", event="voice_resumed")

    def _start_listening_for_wakeword(self) -> None:
        self._set_state(VoiceState.LISTENING_FOR_WAKEWORD)
        if not self._wakeword_provider.is_listening():
            self._wakeword_provider.start(on_wake=self._on_wake_detected)

    # -------------------------------------------------------------------------
    # Pipeline Processing (Wake -> Listen -> STT -> AI -> TTS)
    # -------------------------------------------------------------------------

    def trigger_wake(self) -> None:
        """Directly trigger wake event from UI or testing."""
        self._on_wake_detected()

    def _on_wake_detected(self) -> None:
        """Callback invoked when wake phrase ('Hey JARVIS') is detected."""
        with self._state_lock:
            # Only transition to LISTENING if currently waiting for wake-word or idle
            if self._state not in (VoiceState.LISTENING_FOR_WAKEWORD, VoiceState.IDLE):
                return
            self._interrupt_event.clear()

        # Stop wake-word detector temporarily while capturing command speech
        if self._wakeword_provider.is_listening():
            self._wakeword_provider.stop()

        self._set_state(VoiceState.LISTENING)
        # Launch speech capture and processing in background worker thread
        self._active_worker = threading.Thread(
            target=self._process_voice_interaction,
            name="JARVIS-VoiceWorker",
            daemon=True,
        )
        self._active_worker.start()

    def _process_voice_interaction(self) -> None:
        """Sequential execution of speech capture, STT, AI thinking, and vocalization."""
        try:
            # 1. Capture user speech
            audio_data = self._record_speech_input()
            if self._interrupt_event.is_set():
                self._handle_interruption()
                return

            # 2. Transition to PROCESSING: Speech-to-Text
            self._set_state(VoiceState.PROCESSING)
            if not self._stt_provider.is_available():
                raise RuntimeError(f"STT provider '{self._stt_provider.name}' is unavailable.")

            transcript_res = self._stt_provider.transcribe(audio_data)
            transcript_text = transcript_res.text if hasattr(transcript_res, "text") else str(transcript_res)
            confidence = getattr(transcript_res, "confidence", 1.0)
            is_silent = getattr(transcript_res, "is_silent", False)

            logger.info(
                f"Transcribed speech: '{transcript_text}' (confidence={confidence:.2f})",
                event="stt_completed",
                text=transcript_text,
                confidence=confidence,
            )

            if self._interrupt_event.is_set():
                self._handle_interruption()
                return

            if is_silent or not transcript_text or not transcript_text.strip():
                logger.info("No speech detected in audio stream. Returning to standby.", event="voice_empty")
                self._return_to_standby()
                return

            # 3. AI Processing
            response_text = self._generate_ai_response(transcript_text)
            for listener in self._interaction_listeners:
                try:
                    listener(transcript_text, response_text)
                except Exception as ex:
                    logger.debug(f"Interaction listener error: {ex}")

            if self._interrupt_event.is_set():
                self._handle_interruption()
                return

            # 4. Transition to SPEAKING: Text-to-Speech
            self._set_state(VoiceState.SPEAKING)
            self._tts_provider.speak(
                text=response_text,
                interrupt_check=lambda: self._interrupt_event.is_set(),
            )

            # 5. Return to standby
            if self._interrupt_event.is_set():
                self._handle_interruption()
            else:
                self._return_to_standby()

        except Exception as e:
            logger.error(f"Error during voice interaction pipeline: {e}", event="voice_pipeline_error", exc_info=True)
            self._set_state(VoiceState.ERROR)
            # Recover back to listening after a brief fault interval
            time.sleep(1.0)
            if self._is_running and self._state != VoiceState.PAUSED:
                self._return_to_standby()

    def _record_speech_input(self) -> bytes:
        """Record audio input from audio capture device."""
        self._recorded_audio_buffer.clear()

        # For mock input (deterministic unit tests), read single chunk
        if isinstance(self._audio_input, MockAudioInput):
            audio_chunk = self._audio_input.read_chunk()
            self._recorded_audio_buffer.extend(audio_chunk)
        elif hasattr(self._audio_input, "record_phrase"):
            phrase_data = self._audio_input.record_phrase(
                max_duration=6.0,
                min_duration=1.0,
                silence_timeout=1.0,
                interrupt_check=lambda: self._interrupt_event.is_set(),
            )
            self._recorded_audio_buffer.extend(phrase_data)
        else:
            audio_chunk = self._audio_input.read_chunk()
            self._recorded_audio_buffer.extend(audio_chunk)

        # Check if conversation recording is persisted according to privacy settings
        if self.settings.voice.record_conversations:
            logger.debug("Recording conversation audio to disk per privacy configuration.")

        return bytes(self._recorded_audio_buffer)

    def _generate_ai_response(self, prompt: str) -> str:
        """Generate response via configured AI handler or default placeholder."""
        if self._ai_handler:
            try:
                return self._ai_handler(prompt)
            except Exception as e:
                logger.error(f"Error querying AI handler: {e}", event="ai_query_error")
                return f"I encountered an error processing your request: {e}"
        return f"I received your request: '{prompt}'. How may I assist you further?"

    # -------------------------------------------------------------------------
    # Interruption & Standby Recovery
    # -------------------------------------------------------------------------

    def interrupt_speech(self) -> None:
        """Immediately interrupt ongoing speech synthesis or speech processing."""
        logger.info("Speech interruption requested by user.", event="user_interrupt")
        self._interrupt_event.set()
        if self._tts_provider and self._tts_provider.is_speaking():
            self._tts_provider.stop()
        if self._state == VoiceState.SPEAKING:
            self._handle_interruption()

    def _handle_interruption(self) -> None:
        """Handle interrupted state and transition safely back to standby."""
        logger.info("Voice interaction interrupted cleanly.", event="interruption_handled")
        self._interrupt_event.clear()
        self._return_to_standby()

    def _return_to_standby(self) -> None:
        """Return orchestrator back to wake-word detection or idle state."""
        with self._state_lock:
            if not self._is_running or self._state == VoiceState.PAUSED:
                return
        if self.settings.wakeword.enabled:
            self._start_listening_for_wakeword()
        else:
            self._set_state(VoiceState.IDLE)
