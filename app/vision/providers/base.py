"""Provider-independent Vision interface for JARVIS Phase 13."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional, Union

from app.vision.models import VisionResult


class BaseVisionProvider(ABC):
    """Abstract interface defining vision, screen understanding, and visual reasoning capabilities."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name identifier."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Verify provider availability and credential readiness."""
        pass

    @abstractmethod
    def analyze_image(
        self,
        image_path: Union[str, Path],
        prompt: Optional[str] = None,
        **kwargs: Any,
    ) -> VisionResult:
        """General multi-purpose image analysis based on prompt."""
        pass

    @abstractmethod
    def describe_image(self, image_path: Union[str, Path]) -> VisionResult:
        """Provide detailed natural-language description of visible content."""
        pass

    @abstractmethod
    def extract_text(self, image_path: Union[str, Path]) -> VisionResult:
        """Extract all visible textual information from the image."""
        pass

    @abstractmethod
    def detect_ui_elements(self, image_path: Union[str, Path]) -> VisionResult:
        """Detect and classify UI controls (buttons, inputs, menus, windows, dialogs)."""
        pass

    @abstractmethod
    def analyze_screen(
        self,
        screenshot_path: Union[str, Path],
        context: Optional[str] = None,
    ) -> VisionResult:
        """Comprehensive screen analysis: applications, windows, layout, elements, text, notifications."""
        pass

    @abstractmethod
    def analyze_error(
        self,
        image_path: Union[str, Path],
        context: Optional[str] = None,
    ) -> VisionResult:
        """Specialized error analysis: identify fault dialogs, tracebacks, crash notices, and root causes."""
        pass

    @abstractmethod
    def analyze_document(self, image_path: Union[str, Path]) -> VisionResult:
        """Analyze documents, forms, receipts, or text-heavy scans."""
        pass

    @abstractmethod
    def analyze_chart(self, image_path: Union[str, Path]) -> VisionResult:
        """Analyze data charts, graphs, plots, diagrams, and figures."""
        pass
