"""Text-to-Speech provider implementations and factory."""

import sys
import threading
import time
from typing import Callable, List, Optional
from app.config.settings import VoiceSettings
from app.logging import get_logger
from app.voice.interfaces import TextToSpeechProvider
from app.voice.mock import MockTTSProvider

logger = get_logger("voice.tts")


class WindowsSapiTTSProvider(TextToSpeechProvider):
    """Windows SAPI TTS implementation supporting interruption and volume/rate controls."""

    def __init__(self, voice_name: str = "default", rate: float = 1.0, volume: float = 1.0):
        self._voice_name = voice_name
        self._speed = rate
        self._volume = volume
        self._is_speaking = False
        self._stop_requested = False
        self._output_device: Optional[str] = None
        self._sapi = None
        self._lock = threading.RLock()
        self._init_sapi()

    def _init_sapi(self) -> None:
        """Initialize Windows SAPI voice engine if on Windows."""
        if sys.platform == "win32":
            try:
                import pythoncom
                import win32com.client
                pythoncom.CoInitialize()
                self._sapi = win32com.client.Dispatch("SAPI.SpVoice")
                logger.debug("Windows SAPI SpVoice initialized successfully.", event="sapi_initialized")
            except Exception as e:
                logger.debug(f"SAPI direct dispatch unavailable: {e}. Using simulated synthesis.", event="sapi_fallback")

    def _get_sapi(self):
        """Thread-safe acquisition of SAPI SpVoice with COM apartment initialization."""
        if sys.platform != "win32":
            return None
        try:
            import pythoncom
            import win32com.client
            try:
                pythoncom.CoInitialize()
            except Exception:
                pass
            return win32com.client.Dispatch("SAPI.SpVoice")
        except Exception as e:
            logger.debug(f"Could not dispatch SAPI SpVoice on current thread: {e}")
            return self._sapi

    @property
    def name(self) -> str:
        return "windows_sapi"

    def speak(self, text: str, interrupt_check: Optional[Callable[[], bool]] = None) -> None:
        if not text:
            return

        with self._lock:
            self._is_speaking = True
            self._stop_requested = False

        if interrupt_check and interrupt_check():
            with self._lock:
                self._is_speaking = False
            return

        logger.info(f"Vocalizing: '{text[:60]}...'", event="tts_speaking")

        sapi = self._get_sapi()
        if sapi:
            try:
                # Apply speech rate: SAPI rate is -10 to 10
                sapi_rate = int((self._speed - 1.0) * 10)
                try:
                    sapi.Rate = max(-10, min(10, sapi_rate))
                except Exception:
                    pass

                # Apply speech volume: SAPI volume is 0 to 100
                try:
                    sapi.Volume = int(self._volume * 100)
                except Exception:
                    pass

                # Apply voice if specific voice requested
                if self._voice_name and self._voice_name != "default":
                    try:
                        voices = sapi.GetVoices()
                        for i in range(voices.Count):
                            desc = voices.Item(i).GetDescription()
                            if self._voice_name.lower() in desc.lower():
                                sapi.Voice = voices.Item(i)
                                break
                    except Exception:
                        pass

                # Speak asynchronously: 1 = SVSFlagsAsync
                sapi.Speak(text, 1)

                # Poll until speech completes or interruption occurs
                while not sapi.WaitUntilDone(100):
                    if self._stop_requested or (interrupt_check and interrupt_check()):
                        logger.info("Speech playback interrupted by user.", event="tts_interrupted")
                        try:
                            # 2 = SVSFPurgeBeforeSpeak (clears queued audio immediately)
                            sapi.Speak("", 2)
                        except Exception:
                            pass
                        break

            except Exception as e:
                logger.warning(f"Error during SAPI vocalization: {e}", event="sapi_speak_error")
            finally:
                try:
                    import pythoncom
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
        else:
            # Fallback simulation if SAPI is not available
            words = text.split(" ")
            chunk_size = max(1, len(words) // 4)
            chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
            for chunk in chunks:
                if self._stop_requested or (interrupt_check and interrupt_check()):
                    break
                time.sleep(0.04 * len(chunk.split()))

        with self._lock:
            self._is_speaking = False

    def stop(self) -> None:
        with self._lock:
            self._stop_requested = True
            self._is_speaking = False
        sapi = self._get_sapi()
        if sapi:
            try:
                sapi.Speak("", 2)
            except Exception:
                pass

    def is_speaking(self) -> bool:
        with self._lock:
            return self._is_speaking

    def set_speed(self, speed: float) -> None:
        self._speed = max(0.5, min(2.0, speed))
        if self._sapi:
            sapi_rate = int((self._speed - 1.0) * 10)
            try:
                self._sapi.Rate = max(-10, min(10, sapi_rate))
            except Exception:
                pass

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, volume))
        if self._sapi:
            try:
                self._sapi.Volume = int(self._volume * 100)
            except Exception:
                pass

    def list_voices(self) -> List[str]:
        sapi = self._get_sapi()
        if sapi:
            try:
                voices = []
                for i in range(sapi.GetVoices().Count):
                    voices.append(sapi.GetVoices().Item(i).GetDescription())
                if voices:
                    return voices
            except Exception:
                pass
        return ["Windows Default Voice", "JARVIS Neutral"]

    def set_voice(self, voice_name: str) -> None:
        self._voice_name = voice_name

    def set_output_device(self, device_name: Optional[str]) -> None:
        self._output_device = device_name


def create_tts_provider(settings: VoiceSettings) -> TextToSpeechProvider:
    """Instantiate configured TTS provider based on configuration."""
    engine = (settings.tts_provider or settings.tts_engine).lower().strip()
    rate = settings.tts_speed if settings.tts_speed != 1.0 else settings.rate
    vol = settings.tts_volume if settings.tts_volume != 1.0 else settings.volume
    voice = settings.tts_voice if settings.tts_voice != "default" else settings.voice_name

    if engine in ("mock", "test"):
        provider = MockTTSProvider()
        provider.set_speed(rate)
        provider.set_volume(vol)
        return provider
    elif engine in ("system", "sapi", "pyttsx3", "windows"):
        return WindowsSapiTTSProvider(voice_name=voice, rate=rate, volume=vol)
    return MockTTSProvider()
