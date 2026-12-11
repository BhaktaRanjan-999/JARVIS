"""Text-to-Speech package."""

from app.voice.tts.provider import WindowsSapiTTSProvider, create_tts_provider

__all__ = ["WindowsSapiTTSProvider", "create_tts_provider"]
