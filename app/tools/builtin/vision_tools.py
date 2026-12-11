"""Vision and Screen Understanding builtin tools for JARVIS Phase 13."""

from pathlib import Path
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult
from app.vision.camera import CameraDisabledError, CameraService
from app.vision.error_analyzer import VisualErrorAnalyzer
from app.vision.input_handler import ImageValidationError
from app.vision.models import UIElementType, VisionResult
from app.vision.screen_analyzer import ScreenAnalyzer

logger = get_logger("tools.vision")


def _get_arg(params: Any, key: str, default: Any = None) -> Any:
    """Helper to extract an argument from either a Pydantic model or dictionary."""
    if hasattr(params, key):
        val = getattr(params, key)
        return val if val is not None else default
    elif isinstance(params, dict):
        return params.get(key, default)
    return default


# =============================================================================
# Tool 1: Analyze Screen
# =============================================================================
class AnalyzeScreenInput(BaseModel):
    context: Optional[str] = Field(default=None, description="Optional conversational context or question")
    all_screens: bool = Field(default=True, description="Capture all monitors if multi-monitor")
    bbox: Optional[list[int]] = Field(default=None, description="Optional bounding box [left, top, right, bottom]")


class AnalyzeScreenTool(BaseTool):
    """Capture and analyze the active desktop screen, open windows, UI layout, and visible context."""

    def __init__(self, screen_analyzer: ScreenAnalyzer):
        self.screen_analyzer = screen_analyzer

    @property
    def name(self) -> str:
        return "analyze_screen"

    @property
    def description(self) -> str:
        return "Capture and analyze the desktop screen, open windows, layout, visible text, and active application context."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return AnalyzeScreenInput

    def execute(self, params: Any) -> ToolResult:
        context = _get_arg(params, "context")
        bbox = _get_arg(params, "bbox")

        try:
            result = self.screen_analyzer.analyze_screen(context=context, bbox=bbox)
            return ToolResult.ok(
                data=result.model_dump(),
                message=result.format_summary(),
            )
        except Exception as e:
            logger.error(f"analyze_screen failed: {e}", event="tool_analyze_screen_error")
            return ToolResult.fail(f"Screen analysis failed: {str(e)}")


# =============================================================================
# Tool 2: Analyze Local Image
# =============================================================================
class AnalyzeImageInput(BaseModel):
    image_path: str = Field(description="Path to local image file (PNG, JPG, WEBP, BMP)")
    prompt: Optional[str] = Field(default=None, description="Specific question or inspection prompt")


class AnalyzeImageTool(BaseTool):
    """Analyze a user-specified local image file with format and size validation."""

    def __init__(self, screen_analyzer: ScreenAnalyzer):
        self.screen_analyzer = screen_analyzer

    @property
    def name(self) -> str:
        return "analyze_image"

    @property
    def description(self) -> str:
        return "Analyze a local image file (PNG, JPG, WEBP, BMP) with path security validation and extract description and content."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return AnalyzeImageInput

    def execute(self, params: Any) -> ToolResult:
        image_path = _get_arg(params, "image_path")
        prompt = _get_arg(params, "prompt")

        if not image_path:
            return ToolResult.fail("Parameter 'image_path' is required.")

        try:
            result = self.screen_analyzer.analyze_local_image(image_path, prompt=prompt)
            return ToolResult.ok(
                data=result.model_dump(),
                message=result.format_summary(),
            )
        except ImageValidationError as val_err:
            return ToolResult.fail(f"Image validation failed: {str(val_err)}")
        except Exception as e:
            logger.error(f"analyze_image failed: {e}", event="tool_analyze_image_error")
            return ToolResult.fail(f"Image analysis failed: {str(e)}")


# =============================================================================
# Tool 3: Read Image / Screen Text (OCR)
# =============================================================================
class ReadImageTextInput(BaseModel):
    image_path: Optional[str] = Field(default=None, description="Optional path to image file. If omitted, reads screen text.")
    bbox: Optional[list[int]] = Field(default=None, description="Optional crop bounding box [left, top, right, bottom]")


class ReadImageTextTool(BaseTool):
    """Perform optical character recognition (OCR) on screen or an image file to extract visible text."""

    def __init__(self, screen_analyzer: ScreenAnalyzer):
        self.screen_analyzer = screen_analyzer

    @property
    def name(self) -> str:
        return "read_image_text"

    @property
    def description(self) -> str:
        return "Perform optical character recognition (OCR) on the screen or an image file to extract visible text."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ReadImageTextInput

    def execute(self, params: Any) -> ToolResult:
        image_path = _get_arg(params, "image_path")
        bbox = _get_arg(params, "bbox")

        try:
            if image_path:
                result = self.screen_analyzer.analyze_local_image(image_path, prompt="Extract all text via OCR")
            else:
                result = self.screen_analyzer.extract_screen_text(bbox=bbox)

            text_content = result.get_full_text()
            return ToolResult.ok(
                data=result.model_dump(),
                message=f"Extracted Text:\n{text_content}" if text_content else "No text detected.",
            )
        except Exception as e:
            logger.error(f"read_image_text failed: {e}", event="tool_read_text_error")
            return ToolResult.fail(f"Text extraction failed: {str(e)}")


# =============================================================================
# Tool 4: Detect Screen UI Elements
# =============================================================================
class DetectScreenElementsInput(BaseModel):
    bbox: Optional[list[int]] = Field(default=None, description="Optional region bounding box [left, top, right, bottom]")
    element_type: Optional[str] = Field(default=None, description="Filter by element type (BUTTON, INPUT, DIALOG, etc.)")


class DetectScreenElementsTool(BaseTool):
    """Visually detect and classify UI elements on screen (strictly descriptive; does not click)."""

    def __init__(self, screen_analyzer: ScreenAnalyzer):
        self.screen_analyzer = screen_analyzer

    @property
    def name(self) -> str:
        return "detect_screen_elements"

    @property
    def description(self) -> str:
        return (
            "Visually detect and classify UI controls (buttons, inputs, menus, links, dialogs) on screen. "
            "Strictly descriptive; does NOT authorize or perform autonomous clicks."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return DetectScreenElementsInput

    def execute(self, params: Any) -> ToolResult:
        bbox = _get_arg(params, "bbox")
        filter_type = _get_arg(params, "element_type")

        try:
            result = self.screen_analyzer.detect_screen_elements(bbox=bbox)
            elements = result.detected_elements

            if filter_type:
                ft_upper = filter_type.strip().upper()
                elements = [e for e in elements if e.type.value == ft_upper]
                result.detected_elements = elements

            summary_lines = [f"Detected {len(elements)} UI elements:"]
            for el in elements:
                coords = f"bounds={el.bounding_box}" if el.bounding_box else ""
                label_part = f" label='{el.label}'" if el.label else ""
                text_part = f" text='{el.text}'" if el.text else ""
                summary_lines.append(f"  • [{el.type.value}] id={el.id}{label_part}{text_part} ({coords}, conf={el.confidence:.2f})")

            return ToolResult.ok(
                data=result.model_dump(),
                message="\n".join(summary_lines),
            )
        except Exception as e:
            logger.error(f"detect_screen_elements failed: {e}", event="tool_detect_elements_error")
            return ToolResult.fail(f"Element detection failed: {str(e)}")


# =============================================================================
# Tool 5: Analyze Error Screenshot
# =============================================================================
class AnalyzeErrorScreenshotInput(BaseModel):
    screenshot_path: Optional[str] = Field(default=None, description="Optional custom screenshot path")
    context: Optional[str] = Field(default=None, description="Contextual notes on error reproduction")


class AnalyzeErrorScreenshotTool(BaseTool):
    """Capture or inspect error dialogs, tracebacks, or crash warnings, explain causes, and suggest safe steps."""

    def __init__(self, error_analyzer: VisualErrorAnalyzer):
        self.error_analyzer = error_analyzer

    @property
    def name(self) -> str:
        return "analyze_error_screenshot"

    @property
    def description(self) -> str:
        return (
            "Capture or inspect on-screen error dialogs, terminal tracebacks, or crash warnings, "
            "explain root causes, correlate with active project codebase, and suggest safe next steps."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return AnalyzeErrorScreenshotInput

    def execute(self, params: Any) -> ToolResult:
        screenshot_path = _get_arg(params, "screenshot_path")
        context = _get_arg(params, "context")

        try:
            result = self.error_analyzer.analyze_error_screenshot(
                screenshot_path=screenshot_path,
                context=context,
            )
            return ToolResult.ok(
                data=result.model_dump(),
                message=result.format_summary(),
            )
        except Exception as e:
            logger.error(f"analyze_error_screenshot failed: {e}", event="tool_analyze_error_error")
            return ToolResult.fail(f"Error screenshot analysis failed: {str(e)}")


# =============================================================================
# Tool 6: Analyze Clipboard Image
# =============================================================================
class AnalyzeClipboardImageInput(BaseModel):
    prompt: Optional[str] = Field(default=None, description="Optional question or inspection instruction")


class AnalyzeClipboardImageTool(BaseTool):
    """Analyze the bitmap image currently copied on the Windows clipboard."""

    def __init__(self, screen_analyzer: ScreenAnalyzer):
        self.screen_analyzer = screen_analyzer

    @property
    def name(self) -> str:
        return "analyze_clipboard_image"

    @property
    def description(self) -> str:
        return "Inspect and analyze the bitmap image currently copied on the Windows clipboard."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return AnalyzeClipboardImageInput

    def execute(self, params: Any) -> ToolResult:
        prompt = _get_arg(params, "prompt")

        try:
            clip_path = self.screen_analyzer.input_handler.grab_clipboard_image()
            if not clip_path:
                return ToolResult.fail("No valid image data was found on the clipboard.")

            result = self.screen_analyzer.analyze_local_image(clip_path, prompt=prompt)
            # Cleanup temporary clipboard file
            self.screen_analyzer.input_handler.cleanup_temp_file(clip_path)

            return ToolResult.ok(
                data=result.model_dump(),
                message=result.format_summary(),
            )
        except Exception as e:
            logger.error(f"analyze_clipboard_image failed: {e}", event="tool_clipboard_image_error")
            return ToolResult.fail(f"Clipboard image analysis failed: {str(e)}")


# =============================================================================
# Tool 7: Capture Camera Frame (SENSITIVE)
# =============================================================================
class CaptureCameraFrameInput(BaseModel):
    prompt: Optional[str] = Field(default=None, description="Optional analysis prompt for camera frame")


class CaptureCameraFrameTool(BaseTool):
    """Capture a single explicit camera frame with user authorization. Requires camera enabled in settings."""

    def __init__(self, camera_service: CameraService):
        self.camera_service = camera_service

    @property
    def name(self) -> str:
        return "capture_camera_frame"

    @property
    def description(self) -> str:
        return (
            "Capture a single explicit camera/webcam frame for visual analysis. "
            "Requires explicit setting JARVIS_VISION__CAMERA_ENABLED=true and SENSITIVE permission authorization."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SENSITIVE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CaptureCameraFrameInput

    def execute(self, params: Any) -> ToolResult:
        prompt = _get_arg(params, "prompt")

        try:
            result = self.camera_service.capture_frame(prompt=prompt)
            return ToolResult.ok(
                data=result.model_dump(),
                message=result.format_summary(),
            )
        except CameraDisabledError as c_err:
            return ToolResult.fail(str(c_err))
        except Exception as e:
            logger.error(f"capture_camera_frame failed: {e}", event="tool_camera_frame_error")
            return ToolResult.fail(f"Camera frame capture failed: {str(e)}")
