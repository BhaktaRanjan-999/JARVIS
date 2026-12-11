"""Voice subsystem for JARVIS."""

from app.voice.audio import AudioInput, AudioOutput
from app.voice.base import BaseVoiceService, BaseWakeWordService
from app.voice.interfaces import (
    WakeWordProvider,
    SpeechToTextProvider,
    TextToSpeechProvider,
)
from app.voice.mock import (
    MockAudioInput,
    MockAudioOutput,
    MockWakeWordProvider,
    MockSTTProvider,
    MockTTSProvider,
)
from app.voice.orchestrator import VoicePipelineOrchestrator
from app.voice.privacy import PrivacyMonitor
from app.voice.states import VoiceState
from app.voice.stt.provider import LocalSystemSTTProvider, create_stt_provider
from app.voice.tts.provider import WindowsSapiTTSProvider, create_tts_provider
from app.voice.wakeword.provider import LightweightWakeWordProvider, create_wakeword_provider
from app.voice.wakeword.service import PlaceholderWakeWordService

__all__ = [
    "VoiceState",
    "AudioInput",
    "AudioOutput",
    "WakeWordProvider",
    "SpeechToTextProvider",
    "TextToSpeechProvider",
    "PrivacyMonitor",
    "VoicePipelineOrchestrator",
    "MockAudioInput",
    "MockAudioOutput",
    "MockWakeWordProvider",
    "MockSTTProvider",
    "MockTTSProvider",
    "LocalSystemSTTProvider",
    "create_stt_provider",
    "WindowsSapiTTSProvider",
    "create_tts_provider",
    "LightweightWakeWordProvider",
    "create_wakeword_provider",
    "BaseVoiceService",
    "BaseWakeWordService",
    "PlaceholderWakeWordService",
]
