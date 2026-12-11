"""Privacy monitor ensuring transparency around microphone recording and audio playback."""

from typing import Callable, List, Optional
from app.config.settings import VoiceSettings
from app.logging import get_logger

logger = get_logger("voice.privacy")


class PrivacyMonitor:
    """Monitors and broadcasts real-time microphone and audio output activity."""

    def __init__(self, settings: Optional[VoiceSettings] = None):
        self.settings = settings
        self._wake_word_active: bool = False
        self._recording_speech: bool = False
        self._speaking_active: bool = False
        self._listeners: List[Callable[[dict], None]] = []

    @property
    def is_wake_detection_active(self) -> bool:
        """True if lightweight local wake-word listener is scanning audio."""
        return self._wake_word_active

    @property
    def is_actively_recording_speech(self) -> bool:
        """True ONLY when user triggered wake-word and microphone is recording input speech."""
        return self._recording_speech

    @property
    def is_speaking(self) -> bool:
        """True when text-to-speech is vocalizing output."""
        return self._speaking_active

    @property
    def is_recording_persisted(self) -> bool:
        """True only if the user explicitly enabled conversation recording in settings."""
        return bool(self.settings and self.settings.record_conversations)

    def add_listener(self, callback: Callable[[dict], None]) -> None:
        """Register a callback for privacy status changes."""
        self._listeners.append(callback)

    def update_status(
        self,
        wake_word_active: Optional[bool] = None,
        recording_speech: Optional[bool] = None,
        speaking_active: Optional[bool] = None,
    ) -> None:
        """Update activity flags and broadcast to listeners."""
        changed = False
        if wake_word_active is not None and wake_word_active != self._wake_word_active:
            self._wake_word_active = wake_word_active
            changed = True
        if recording_speech is not None and recording_speech != self._recording_speech:
            self._recording_speech = recording_speech
            changed = True
        if speaking_active is not None and speaking_active != self._speaking_active:
            self._speaking_active = speaking_active
            changed = True

        if changed:
            status = self.get_status()
            logger.debug(
                f"Privacy status: WakeListening={status['wake_word_active']}, "
                f"RecordingSpeech={status['recording_speech']}, Speaking={status['speaking_active']}",
                event="privacy_status_changed",
            )
            for listener in self._listeners:
                try:
                    listener(status)
                except Exception as e:
                    logger.error(f"Error in privacy listener callback: {e}", event="listener_error")

    def get_status(self) -> dict:
        """Return snapshot of current privacy metrics."""
        return {
            "wake_word_active": self._wake_word_active,
            "recording_speech": self._recording_speech,
            "speaking_active": self._speaking_active,
            "recording_persisted": self.is_recording_persisted,
        }
