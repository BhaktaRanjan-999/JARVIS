"""Domain models and data structures for Vision & Screen Understanding (Phase 13).

Provides typed representations for UI elements, text blocks, screen analysis,
and visual reasoning results with strict uncertainty tracking.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class UIElementType(str, Enum):
    """Categorization of detected user interface elements."""
    BUTTON = "BUTTON"
    TEXT = "TEXT"
    INPUT = "INPUT"
    CHECKBOX = "CHECKBOX"
    RADIO = "RADIO"
    MENU = "MENU"
    ICON = "ICON"
    TAB = "TAB"
    WINDOW = "WINDOW"
    DIALOG = "DIALOG"
    LINK = "LINK"
    IMAGE = "IMAGE"
    TABLE = "TABLE"
    UNKNOWN = "UNKNOWN"


class ImageSourceType(str, Enum):
    """Source origin of visual input."""
    SCREENSHOT = "SCREENSHOT"
    IMAGE_FILE = "IMAGE_FILE"
    BROWSER = "BROWSER"
    CLIPBOARD = "CLIPBOARD"
    APPLICATION = "APPLICATION"
    CAMERA = "CAMERA"
    UNKNOWN = "UNKNOWN"


class ConfidenceLevel(str, Enum):
    """Qualitative uncertainty levels for visual detections."""
    CLEARLY_VISIBLE = "clearly_visible"  # >= 0.85
    LIKELY = "likely"                    # >= 0.60
    UNCERTAIN = "uncertain"              # >= 0.30
    NOT_DETECTED = "not_detected"        # < 0.30


class UIElement(BaseModel):
    """Structured representation of a visually detected UI component."""
    id: str = Field(description="Unique identifier for the element")
    type: UIElementType = Field(default=UIElementType.UNKNOWN, description="Element type")
    label: Optional[str] = Field(default=None, description="Descriptive label or accessible name")
    text: Optional[str] = Field(default=None, description="Visible text within or adjacent to element")
    bounding_box: Optional[list[int]] = Field(
        default=None,
        description="Bounding coordinates [left, top, right, bottom] in pixels",
    )
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Detection confidence score")
    enabled: Optional[bool] = Field(default=None, description="Whether element appears visually enabled")
    location_hint: Optional[str] = Field(
        default=None,
        description="Relative visual position, e.g. 'top-right', 'center', 'toolbar'",
    )


class TextBlock(BaseModel):
    """Extracted text snippet with bounding box and confidence."""
    text: str = Field(description="Recognized string")
    bounding_box: Optional[list[int]] = Field(default=None, description="Coordinates [left, top, right, bottom]")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="OCR recognition confidence")
    language: Optional[str] = Field(default=None, description="Detected or assumed language code")


class VisionResult(BaseModel):
    """Comprehensive result of visual analysis or OCR extraction."""
    success: bool = Field(description="Whether analysis completed successfully")
    description: str = Field(default="", description="Natural-language description of image contents")
    extracted_text: list[str] = Field(default_factory=list, description="List of recognized text lines/tokens")
    text_blocks: list[TextBlock] = Field(default_factory=list, description="Structured OCR text blocks with bounds")
    detected_elements: list[UIElement] = Field(default_factory=list, description="Detected UI controls and components")
    errors: list[str] = Field(default_factory=list, description="Identified on-screen error messages or issues")
    warnings: list[str] = Field(default_factory=list, description="Identified warning notifications or cautions")
    observations: list[str] = Field(default_factory=list, description="Notable visual cues or contextual notes")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Overall analysis confidence score")
    provider: str = Field(default="mock", description="Name of the vision provider that generated this result")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO 8601 timestamp of analysis",
    )
    source_type: ImageSourceType = Field(default=ImageSourceType.UNKNOWN, description="Source type of image")
    image_path: Optional[str] = Field(default=None, description="Path to transient image analyzed, if any")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional provider-specific metadata")
    error_message: Optional[str] = Field(default=None, description="Error reason if success is False")

    @property
    def confidence_level(self) -> ConfidenceLevel:
        """Classify overall confidence into qualitative uncertainty level."""
        if self.confidence >= 0.85:
            return ConfidenceLevel.CLEARLY_VISIBLE
        elif self.confidence >= 0.60:
            return ConfidenceLevel.LIKELY
        elif self.confidence >= 0.30:
            return ConfidenceLevel.UNCERTAIN
        return ConfidenceLevel.NOT_DETECTED

    def get_full_text(self) -> str:
        """Return full extracted text as newline-delimited string."""
        if self.extracted_text:
            return "\n".join(self.extracted_text)
        elif self.text_blocks:
            return "\n".join(b.text for b in self.text_blocks)
        return ""

    def format_summary(self) -> str:
        """Format a human-readable summary reflecting uncertainty accurately."""
        if not self.success:
            return f"Vision Analysis Failed: {self.error_message or 'Unknown error'}"

        parts = []
        conf_label = {
            ConfidenceLevel.CLEARLY_VISIBLE: "High Confidence",
            ConfidenceLevel.LIKELY: "Likely",
            ConfidenceLevel.UNCERTAIN: "Uncertain / Partially Obscured",
            ConfidenceLevel.NOT_DETECTED: "Low Confidence / Not Clearly Detected",
        }.get(self.confidence_level, "Unknown")

        parts.append(f"[{conf_label}] {self.description}")

        if self.errors:
            parts.append("Errors detected on screen:")
            for err in self.errors:
                parts.append(f"  • {err}")

        if self.detected_elements:
            elem_summary = ", ".join(f"{e.type.value}:{e.label or e.text or e.id}" for e in self.detected_elements[:5])
            if len(self.detected_elements) > 5:
                elem_summary += f" and {len(self.detected_elements) - 5} more"
            parts.append(f"UI Elements ({len(self.detected_elements)}): {elem_summary}")

        if self.extracted_text:
            text_preview = " ".join(self.extracted_text[:3])
            if len(text_preview) > 120:
                text_preview = text_preview[:117] + "..."
            parts.append(f"Text Preview: \"{text_preview}\"")

        return "\n".join(parts)
