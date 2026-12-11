"""Mock OCR provider for deterministic testing and offline operation."""

from collections import deque
from pathlib import Path
from typing import Optional, Union
from PIL import Image

from app.vision.models import TextBlock
from app.vision.ocr.base import BaseOCRProvider


class MockOCRProvider(BaseOCRProvider):
    """Deterministic, configurable mock OCR provider for unit tests and fallback."""

    def __init__(self, default_text: str = "JARVIS Mock OCR: System Ready. No critical errors detected."):
        self.default_text = default_text
        self._canned_texts: deque[str] = deque()
        self._canned_blocks: deque[list[TextBlock]] = deque()
        self._should_fail: bool = False
        self.call_count: int = 0

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return True

    def set_should_fail(self, fail: bool = True) -> None:
        self._should_fail = fail

    def queue_text(self, text: str) -> None:
        """Queue text to return on subsequent extract_text call."""
        self._canned_texts.append(text)

    def queue_blocks(self, blocks: list[TextBlock]) -> None:
        """Queue text blocks to return on subsequent extract_text_blocks call."""
        self._canned_blocks.append(blocks)

    def extract_text(self, image: Union[str, Path, Image.Image]) -> str:
        self.call_count += 1
        if self._should_fail:
            raise RuntimeError("Injected OCR failure")

        if self._canned_texts:
            return self._canned_texts.popleft()

        return self.default_text

    def extract_text_blocks(self, image: Union[str, Path, Image.Image]) -> list[TextBlock]:
        self.call_count += 1
        if self._should_fail:
            raise RuntimeError("Injected OCR failure")

        if self._canned_blocks:
            return self._canned_blocks.popleft()

        # Generate default block matching extract_text
        raw_text = self.extract_text(image)
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        blocks = []
        top = 20
        for i, line in enumerate(lines):
            blocks.append(
                TextBlock(
                    text=line,
                    bounding_box=[30, top + (i * 25), 400, top + (i * 25) + 20],
                    confidence=0.95,
                    language="en",
                )
            )
        return blocks
