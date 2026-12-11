"""Factory for resolving and instantiating OCR providers."""

from app.vision.ocr.base import BaseOCRProvider
from app.vision.ocr.local import LocalOCRProvider
from app.vision.ocr.mock import MockOCRProvider


def get_ocr_provider(provider_type: str = "mock") -> BaseOCRProvider:
    """Resolve and instantiate configured OCR provider."""
    ptype = (provider_type or "mock").strip().lower()
    if ptype == "local":
        return LocalOCRProvider()
    return MockOCRProvider()
