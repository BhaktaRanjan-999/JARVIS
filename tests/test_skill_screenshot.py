"""Tests for Skill 4: Desktop Screenshot Tool."""

import os
from pathlib import Path
import pytest
from PIL import Image

from app.security.permissions import PermissionLevel
from app.tools.builtin.screenshot import ScreenshotInput, ScreenshotTool


def test_screenshot_tool_metadata():
    """Verify screenshot tool properties and required permissions."""
    tool = ScreenshotTool()
    assert tool.name == "take_screenshot"
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE
    assert tool.input_schema == ScreenshotInput


def test_screenshot_tool_capture_and_save(tmp_path):
    """Verify screenshot tool captures and writes PNG file to disk with metadata."""
    tool = ScreenshotTool(default_save_dir=str(tmp_path))
    res = tool.execute(ScreenshotInput(filename="test_snap.png"))

    assert res.success is True
    data = res.data
    assert "file_path" in data
    assert "filename" in data
    assert "width" in data
    assert "height" in data
    assert "size_bytes" in data
    assert data["format"] == "PNG"

    # Verify physical file existence and validity
    saved_file = Path(data["file_path"])
    assert saved_file.exists()
    assert saved_file.is_file()
    assert saved_file.stat().st_size > 0

    # Verify image opens with PIL
    with Image.open(saved_file) as img:
        assert img.format == "PNG"
        assert img.size == (data["width"], data["height"])


def test_screenshot_tool_custom_bounding_box(tmp_path):
    """Verify screenshot tool handles crop bounding box [left, top, right, bottom]."""
    tool = ScreenshotTool()
    res = tool.execute(ScreenshotInput(
        save_dir=str(tmp_path),
        filename="cropped.png",
        bbox=[0, 0, 200, 150],
    ))

    assert res.success is True
    assert res.data["width"] == 200
    assert res.data["height"] == 150


def test_screenshot_tool_invalid_bbox():
    """Verify screenshot tool rejects malformed bbox."""
    tool = ScreenshotTool()
    res = tool.run({"bbox": [0, 0, 100]})  # Only 3 elements
    assert res.success is False
    assert "invalid bbox" in res.error.lower()
