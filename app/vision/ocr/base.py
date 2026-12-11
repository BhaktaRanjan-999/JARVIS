"""Provider-independent OCR interface for JARVIS Phase 13."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Union
from PIL import Image

from app.vision.models import TextBlock


class BaseOCRProvider(ABC):
    """Abstract base class for optical character recognition providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check whether OCR engine dependencies and binaries are accessible."""
        pass

    @abstractmethod
    def extract_text(self, image: Union[str, Path, Image.Image]) -> str:
        """Extract continuous plain text recognized from image."""
        pass

    @abstractmethod
    def extract_text_blocks(self, image: Union[str, Path, Image.Image]) -> list[TextBlock]:
        """Extract structured text blocks with pixel bounding boxes and confidence."""
        pass
