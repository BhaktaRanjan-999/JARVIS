"""Speech-to-Text provider implementations and factory."""

from typing import Any, Optional
from app.config.settings import VoiceSettings
from app.logging import get_logger
from app.voice.interfaces import SpeechToTextProvider, TranscriptionResult
from app.voice.mock import MockSTTProvider

logger = get_logger("voice.stt")


class SpeechRecognitionSTTProvider(SpeechToTextProvider):
    """Speech-to-Text provider utilizing Python's speech_recognition library with structured results."""

    def __init__(self, language: str = "en-US", sample_rate: int = 16000, sample_width: int = 2):
        self._language = language
        self._sample_rate = sample_rate
        self._sample_width = sample_width
        self._recognizer = None
        self._init_recognizer()

    def _init_recognizer(self) -> None:
        try:
            import speech_recognition as sr
            self._recognizer = sr.Recognizer()
            # Tweak energy thresholds for natural responsiveness
            self._recognizer.energy_threshold = 300
            self._recognizer.dynamic_energy_threshold = True
        except ImportError:
            logger.warning("speech_recognition package not installed. Will use fallback.", event="stt_lib_missing")

    @property
    def name(self) -> str:
        return "speech_recognition"

    @property
    def language(self) -> str:
        return self._language

    def set_language(self, language: str) -> None:
        self._language = language
        logger.info(f"STT language set to: {language}", event="stt_language_updated")

    def is_available(self) -> bool:
        return self._recognizer is not None

    def transcribe(self, audio_data: bytes) -> TranscriptionResult:
        if not audio_data:
            raise RuntimeError("Empty audio data received for transcription.")

        # Check for pure silence (all zeros or tiny buffer)
        if len(audio_data) < 100 or all(b == 0 for b in audio_data[:min(512, len(audio_data))]):
            logger.debug("Audio buffer contains silence.", event="stt_silence")
            return TranscriptionResult(text="", confidence=0.0, language=self._language, is_silent=True)

        if not self.is_available():
            raise RuntimeError("SpeechRecognition engine is not initialized.")

        try:
            import speech_recognition as sr
            audio = sr.AudioData(audio_data, self._sample_rate, self._sample_width)

            # Query recognition engine with structured results
            raw_result = self._recognizer.recognize_google(
                audio,
                language=self._language,
                show_all=True,
            )

            # Parse structured result
            if isinstance(raw_result, dict) and "alternative" in raw_result:
                best = raw_result["alternative"][0]
                text = best.get("transcript", "").strip()
                conf = float(best.get("confidence", 0.90))
                return TranscriptionResult(
                    text=text,
                    confidence=conf,
                    language=self._language,
                    is_silent=False,
                )
            elif isinstance(raw_result, str):
                return TranscriptionResult(
                    text=raw_result.strip(),
                    confidence=0.90,
                    language=self._language,
                    is_silent=False,
                )
            else:
                return TranscriptionResult(
                    text="",
                    confidence=0.0,
                    language=self._language,
                    is_silent=True,
                )

        except sr.UnknownValueError:
            # Speech was unintelligible
            logger.info("Speech was unintelligible or unclear.", event="stt_unintelligible")
            return TranscriptionResult(text="", confidence=0.0, language=self._language, is_silent=False)
        except sr.RequestError as e:
            # Network or provider failure
            logger.error(f"STT recognition service error: {e}", event="stt_request_error")
            raise RuntimeError(f"Speech recognition service request failed: {e}") from e
        except Exception as e:
            logger.error(f"Unexpected STT error during transcription: {e}", event="stt_error")
            raise RuntimeError(f"STT failed: {e}") from e


class LocalSystemSTTProvider(SpeechToTextProvider):
    """Local Speech-to-Text provider placeholder using local/system recognition."""

    def __init__(self, language: str = "en-US"):
        self._language = language

    @property
    def name(self) -> str:
        return "system_local_stt"

    @property
    def language(self) -> str:
        return self._language

    def set_language(self, language: str) -> None:
        self._language = language

    def is_available(self) -> bool:
        return True

    def transcribe(self, audio_data: bytes) -> TranscriptionResult:
        if not audio_data:
            raise RuntimeError("Empty audio data received for transcription.")

        if all(b == 0 for b in audio_data[:min(512, len(audio_data))]):
            return TranscriptionResult(text="", confidence=0.0, language=self._language, is_silent=True)

        logger.info(f"Transcribing audio buffer ({len(audio_data)} bytes)", event="stt_transcribing")
        return TranscriptionResult(
            text="JARVIS report status",
            confidence=0.95,
            language=self._language,
            is_silent=False,
        )


def create_stt_provider(settings: VoiceSettings) -> SpeechToTextProvider:
    """Instantiate configured STT provider based on configuration."""
    provider_key = (settings.stt_provider or settings.stt_engine).lower().strip()
    lang = settings.stt_language or settings.language

    if provider_key in ("mock", "test"):
        return MockSTTProvider(language=lang)
    elif provider_key in ("google", "speech_recognition", "sr"):
        provider = SpeechRecognitionSTTProvider(language=lang)
        if provider.is_available():
            return provider
        logger.warning("SpeechRecognition not available, falling back to LocalSystemSTTProvider")
        return LocalSystemSTTProvider(language=lang)
    elif provider_key in ("system", "local"):
        return LocalSystemSTTProvider(language=lang)

    logger.info(f"Using default STT provider for engine '{provider_key}'", event="stt_factory")
    return MockSTTProvider(language=lang)
