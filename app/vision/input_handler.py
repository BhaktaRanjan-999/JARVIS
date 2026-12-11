"""Safe image input abstraction, validation, and lifecycle management for Phase 13.

Supports screenshots, local image files, clipboard bitmaps, and browser views
with format verification, size bounds, and deterministic temporary file cleanup.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import time
from typing import Generator, Optional, Union
import uuid

from PIL import Image

from app.config.paths import resolve_data_path
from app.config.settings import VisionSettings
from app.logging import get_logger

logger = get_logger("vision.input_handler")


class ImageValidationError(Exception):
    """Raised when an image fails format, size, or integrity checks."""
    pass


class ImageInputHandler:
    """Safely ingests, validates, standardizes, and cleans visual inputs."""

    SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    SUPPORTED_PIL_FORMATS = {"PNG", "JPEG", "WEBP", "BMP"}

    # In-memory mock image for offline test environments
    _test_clipboard_image: Optional[Image.Image] = None

    def __init__(self, settings: Optional[VisionSettings] = None):
        self.settings = settings or VisionSettings()
        self.temp_dir = resolve_data_path(self.settings.temp_dir)
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def set_test_clipboard_image(cls, img: Optional[Image.Image]) -> None:
        """Inject simulated clipboard image for unit and integration testing."""
        cls._test_clipboard_image = img

    @classmethod
    def get_test_clipboard_image(cls) -> Optional[Image.Image]:
        return cls._test_clipboard_image

    def validate_and_load_file(self, file_path: Union[str, Path]) -> tuple[Path, Image.Image]:
        """Validate local image file existence, extension, size, and load with PIL.

        Returns canonical resolved Path and validated PIL Image object.
        """
        path = Path(file_path).resolve()

        if not path.exists() or not path.is_file():
            raise ImageValidationError(f"Image file does not exist: '{file_path}'")

        # Format / extension check
        ext = path.suffix.lower()
        if ext not in self.SUPPORTED_EXTENSIONS:
            raise ImageValidationError(
                f"Unsupported image extension '{ext}'. Allowed extensions: {', '.join(sorted(self.SUPPORTED_EXTENSIONS))}"
            )

        # File size check
        max_bytes = int(self.settings.max_image_size_mb * 1024 * 1024)
        file_size = path.stat().st_size
        if file_size > max_bytes:
            raise ImageValidationError(
                f"Image file size ({file_size / (1024*1024):.2f} MB) exceeds maximum allowed limit ({self.settings.max_image_size_mb:.1f} MB)"
            )

        # PIL image integrity check
        try:
            with Image.open(path) as img:
                img.verify()
            # Reopen for actual processing as verify closes/invalidates the stream
            opened_img = Image.open(path)
            opened_img.load()
        except Exception as e:
            raise ImageValidationError(f"Invalid or corrupted image content in '{path}': {e}")

        # Dimension validation
        w, h = opened_img.size
        max_dim = self.settings.max_dimension
        if w > max_dim or h > max_dim:
            # Rescale within max bounds while preserving aspect ratio
            opened_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            logger.info(f"Image resized from {w}x{h} to fit within {max_dim}x{max_dim}", event="image_resized")

        return path, opened_img

    def save_temp_image(self, image: Image.Image, prefix: str = "vision_temp") -> Path:
        """Save a PIL Image instance to the temporary vision directory as PNG."""
        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        unique_id = uuid.uuid4().hex[:8]
        filename = f"{prefix}_{timestamp_str}_{unique_id}.png"
        target_path = self.temp_dir / filename

        # Ensure directory exists
        self.temp_dir.mkdir(parents=True, exist_ok=True)

        try:
            image.save(target_path, format="PNG")
            logger.debug(f"Temporary vision image saved: {target_path}", event="temp_image_saved")
            return target_path
        except Exception as e:
            raise ImageValidationError(f"Failed to write temporary image '{target_path}': {e}")

    def grab_clipboard_image(self) -> Optional[Path]:
        """Capture image data currently on Windows clipboard, if any.

        Returns path to saved temporary PNG, or None if no image on clipboard.
        """
        # 1. Check test mock clipboard first
        if self._test_clipboard_image is not None:
            return self.save_temp_image(self._test_clipboard_image, prefix="clipboard_test")

        # 2. Check Windows system clipboard via PIL ImageGrab
        try:
            from PIL import ImageGrab
            clip_data = ImageGrab.grabclipboard()
            if isinstance(clip_data, Image.Image):
                return self.save_temp_image(clip_data, prefix="clipboard_capture")
            elif isinstance(clip_data, list):
                # On Windows, clipboard might contain list of file paths copied in Explorer
                for item in clip_data:
                    p = Path(item)
                    if p.is_file() and p.suffix.lower() in self.SUPPORTED_EXTENSIONS:
                        _, img = self.validate_and_load_file(p)
                        return self.save_temp_image(img, prefix="clipboard_file")
        except Exception as e:
            logger.warning(f"Failed to inspect clipboard image: {e}", event="clipboard_grab_error")

        return None

    def cleanup_temp_file(self, file_path: Union[str, Path]) -> bool:
        """Safely remove a temporary vision file."""
        try:
            p = Path(file_path).resolve()
            if p.exists() and p.is_file():
                # Safety check: only delete files residing inside the temp directory
                if self.temp_dir in p.parents or p.parent == self.temp_dir:
                    p.unlink()
                    logger.debug(f"Temporary image deleted: {p}", event="temp_image_cleaned")
                    return True
        except Exception as e:
            logger.warning(f"Error cleaning temporary image '{file_path}': {e}")
        return False

    def cleanup_expired_temp_files(self, max_age_seconds: Optional[int] = None) -> int:
        """Scan temp_dir and remove files older than retention policy."""
        if not self.temp_dir.exists():
            return 0

        age_limit = max_age_seconds if max_age_seconds is not None else (self.settings.temp_retention_minutes * 60)
        now_ts = time.time()
        removed_count = 0

        for f in self.temp_dir.glob("vision_temp_*.*"):
            try:
                if (now_ts - f.stat().st_mtime) >= age_limit:
                    f.unlink()
                    removed_count += 1
            except Exception as e:
                logger.debug(f"Failed to clean expired file {f}: {e}")

        for f in self.temp_dir.glob("clipboard_*.*"):
            try:
                if (now_ts - f.stat().st_mtime) >= age_limit:
                    f.unlink()
                    removed_count += 1
            except Exception as e:
                logger.debug(f"Failed to clean expired clipboard file {f}: {e}")

        if removed_count > 0:
            logger.info(f"Cleaned {removed_count} expired temporary vision files", event="temp_cleanup_batch")

        return removed_count

    @contextmanager
    def temp_image_scope(self, image: Image.Image, prefix: str = "vision_scope") -> Generator[Path, None, None]:
        """Context manager saving an image temporarily and guaranteeing cleanup upon exit."""
        temp_path = self.save_temp_image(image, prefix=prefix)
        try:
            yield temp_path
        finally:
            self.cleanup_temp_file(temp_path)
