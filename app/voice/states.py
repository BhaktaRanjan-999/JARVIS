"""Voice interaction states for JARVIS."""

from enum import Enum, auto


class VoiceState(Enum):
    """Explicit runtime states of the voice interaction pipeline.

    IDLE:
        Standby mode, microphone and audio outputs inactive.
    LISTENING_FOR_WAKEWORD:
        Lightweight background detection active, waiting for 'Hey JARVIS'.
    LISTENING:
        Wake word detected. Actively recording user speech from microphone.
    PROCESSING:
        Audio recording finished. Speech-to-text transcription and AI reasoning in progress.
    SPEAKING:
        Text-to-speech actively vocalizing response. Can be interrupted at any moment.
    ERROR:
        An error occurred during audio I/O, speech recognition, or speech synthesis.
    PAUSED:
        Voice interaction explicitly suspended by user.
    """

    IDLE = auto()
    LISTENING_FOR_WAKEWORD = auto()
    LISTENING = auto()
    PROCESSING = auto()
    SPEAKING = auto()
    ERROR = auto()
    PAUSED = auto()

    def display_name(self) -> str:
        """User-friendly string for UI badges and tray display."""
        mapping = {
            VoiceState.IDLE: "Standby",
            VoiceState.LISTENING_FOR_WAKEWORD: 'Listening for "Hey JARVIS"',
            VoiceState.LISTENING: "Listening to Speech...",
            VoiceState.PROCESSING: "Processing...",
            VoiceState.SPEAKING: "Speaking (Click to Interrupt)",
            VoiceState.ERROR: "Voice Error",
            VoiceState.PAUSED: "Voice Paused",
        }
        return mapping.get(self, self.name)
