"""JARVIS Vision & Screen Understanding Subsystem (Phase 13)."""

from app.vision.camera import CameraDisabledError, CameraService
from app.vision.error_analyzer import VisualErrorAnalyzer
from app.vision.input_handler import ImageInputHandler, ImageValidationError
from app.vision.models import (
    ConfidenceLevel,
    ImageSourceType,
    TextBlock,
    UIElement,
    UIElementType,
    VisionResult,
)
from app.vision.ocr import (
    BaseOCRProvider,
    LocalOCRProvider,
    MockOCRProvider,
    get_ocr_provider,
)
from app.vision.privacy import VisionPrivacyProtector
from app.vision.providers import (
    BaseVisionProvider,
    LocalVisionProvider,
    MockVisionProvider,
    OpenAIVisionProvider,
    get_vision_provider,
)
from app.vision.screen_analyzer import ScreenAnalyzer

__all__ = [
    # Models
    "UIElementType",
    "ImageSourceType",
    "ConfidenceLevel",
    "UIElement",
    "TextBlock",
    "VisionResult",
    # Input & Privacy
    "ImageInputHandler",
    "ImageValidationError",
    "VisionPrivacyProtector",
    # Providers & OCR
    "BaseVisionProvider",
    "MockVisionProvider",
    "OpenAIVisionProvider",
    "LocalVisionProvider",
    "get_vision_provider",
    "BaseOCRProvider",
    "MockOCRProvider",
    "LocalOCRProvider",
    "get_ocr_provider",
    # Services
    "ScreenAnalyzer",
    "VisualErrorAnalyzer",
    "CameraService",
    "CameraDisabledError",
]
