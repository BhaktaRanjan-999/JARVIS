"""Speech-to-Text package."""

from app.voice.stt.provider import LocalSystemSTTProvider, create_stt_provider

__all__ = ["LocalSystemSTTProvider", "create_stt_provider"]
