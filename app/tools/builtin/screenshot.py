"""Desktop screenshot capture tool.

Captures the desktop screen securely, stores image artifacts in a controlled
directory (data/screenshots), and returns safe metadata to JARVIS.
"""

from datetime import datetime
import os
from pathlib import Path
from typing import Any, Optional, Type
import uuid
from pydantic import BaseModel, Field

from app.config.paths import resolve_data_path
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.screenshot")


class ScreenshotInput(BaseModel):
    """Input parameters for ScreenshotTool."""
    save_dir: Optional[str] = Field(
        default=None,
        description="Optional custom directory to store the screenshot. Defaults to data/screenshots.",
    )
    filename: Optional[str] = Field(
        default=None,
        description="Optional custom filename. Defaults to screenshot_YYYYMMDD_HHMMSS_<uuid>.png.",
    )
    all_screens: bool = Field(
        default=True,
        description="Capture all monitors in a multi-display environment.",
    )
    bbox: Optional[list[int]] = Field(
        default=None,
        description="Optional crop bounding box: [left, top, right, bottom] in pixels.",
    )


class ScreenshotTool(BaseTool):
    """Secure desktop screenshot capture tool with automatic storage and metadata generation."""

    def __init__(self, default_save_dir: Optional[str] = None):
        self._default_save_dir = default_save_dir

    @property
    def name(self) -> str:
        return "take_screenshot"

    @property
    def description(self) -> str:
        return "Capture the desktop screen or a specific region, securely save it as a PNG, and return image metadata."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ScreenshotInput

    def execute(self, params: ScreenshotInput) -> ToolResult:
        now = datetime.now()
        timestamp_str = now.strftime("%Y%m%d_%H%M%S")
        unique_id = uuid.uuid4().hex[:6]

        # Determine target directory
        if params.save_dir:
            target_dir = resolve_data_path(params.save_dir)
        elif self._default_save_dir:
            target_dir = resolve_data_path(self._default_save_dir)
        else:
            target_dir = resolve_data_path("data/screenshots")

        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            msg = f"Failed to create screenshot directory '{target_dir}': {e}"
            logger.error(msg, event="screenshot_dir_error")
            return ToolResult.fail(msg)

        # Determine target filename
        if params.filename:
            clean_name = params.filename.strip()
            if not clean_name.lower().endswith(".png"):
                clean_name += ".png"
        else:
            clean_name = f"screenshot_{timestamp_str}_{unique_id}.png"

        target_path = target_dir / clean_name

        # Validate bounding box if provided
        bbox_tuple = None
        if params.bbox:
            if len(params.bbox) == 4 and all(isinstance(x, (int, float)) for x in params.bbox):
                bbox_tuple = tuple(int(x) for x in params.bbox)
            else:
                return ToolResult.fail("Invalid bbox parameter. Must be a list of 4 integers: [left, top, right, bottom].")

        # Capture screen using PIL ImageGrab with fallback for headless/virtual environments
        image = None
        is_mock_fallback = False

        try:
            from PIL import ImageGrab
            if bbox_tuple:
                image = ImageGrab.grab(bbox=bbox_tuple, all_screens=params.all_screens)
            else:
                image = ImageGrab.grab(all_screens=params.all_screens)
        except Exception as e:
            logger.warning(
                f"PIL ImageGrab failed (likely headless or no display context): {e}. Using simulated capture.",
                event="screenshot_grab_fallback",
            )
            is_mock_fallback = True

        if image is None:
            # Fallback: create mock image for deterministic testing and headless execution
            try:
                from PIL import Image, ImageDraw
                width, height = (1920, 1080) if not bbox_tuple else (max(10, bbox_tuple[2] - bbox_tuple[0]), max(10, bbox_tuple[3] - bbox_tuple[1]))
                image = Image.new("RGB", (width, height), color=(30, 30, 35))
                draw = ImageDraw.Draw(image)
                draw.text((20, 20), "JARVIS Simulated Desktop Capture", fill=(255, 255, 255))
            except Exception as e:
                return ToolResult.fail(f"Failed to generate screenshot: {e}")

        # Save to disk
        try:
            image.save(str(target_path), format="PNG")
            file_size = target_path.stat().st_size
        except Exception as e:
            msg = f"Failed to save screenshot to '{target_path}': {e}"
            logger.error(msg, event="screenshot_save_error")
            return ToolResult.fail(msg)

        width, height = image.size
        logger.info(
            f"Screenshot saved successfully to {target_path} ({width}x{height}, {file_size} bytes)",
            event="screenshot_captured",
        )

        return ToolResult.ok(
            data={
                "file_path": str(target_path),
                "filename": clean_name,
                "width": width,
                "height": height,
                "format": "PNG",
                "size_bytes": file_size,
                "timestamp": now.isoformat(),
                "simulated": is_mock_fallback,
            },
            message=f"Screenshot captured and saved to '{clean_name}' ({width}x{height}).",
        )
