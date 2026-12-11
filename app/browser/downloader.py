"""Controlled file downloader with URL validation and overwrite protection."""

from datetime import datetime
import os
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse
import httpx

from app.browser.validator import URLValidator
from app.config.paths import get_user_data_dir
from app.config.settings import BrowserSettings
from app.logging import get_logger

logger = get_logger("browser.downloader")


class ControlledDownloader:
    """Safely downloads remote files to a controlled directory without automatic execution."""

    def __init__(self, settings: Optional[BrowserSettings] = None, base_dir: Optional[Path] = None):
        self.settings = settings or BrowserSettings()
        root = base_dir or get_user_data_dir()
        dl_p = Path(self.settings.download_dir)
        self.download_dir = (dl_p if dl_p.is_absolute() else root / dl_p).resolve()
        self.download_dir.mkdir(parents=True, exist_ok=True)

    def download(
        self,
        raw_url: str,
        custom_filename: Optional[str] = None,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Download a file from an approved URL.
        
        Args:
            raw_url: Validated HTTP/HTTPS resource URL.
            custom_filename: Optional custom target filename.
            overwrite: If False, appends timestamp if file already exists.

        Returns:
            Dictionary containing download status and file metadata.
        """
        is_valid, validated_url, reason = URLValidator.validate_url(raw_url)
        if not is_valid:
            logger.warning(f"Download blocked by URL validator: {reason}", event="download_url_invalid", url=raw_url)
            return {"success": False, "error": f"Invalid download URL: {reason}", "url": raw_url}

        # Determine target filename
        if custom_filename:
            target_name = Path(custom_filename).name
        else:
            path_part = urlparse(validated_url).path.rstrip("/")
            target_name = Path(path_part).name if path_part else "downloaded_file.bin"
            if not target_name:
                target_name = "downloaded_file.bin"

        dest_path = self.download_dir / target_name

        # Prevent silent overwrite
        if dest_path.exists() and not overwrite:
            stem = dest_path.stem
            suffix = dest_path.suffix
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest_path = self.download_dir / f"{stem}_{timestamp}{suffix}"

        logger.info(f"Downloading '{validated_url}' to '{dest_path}'", event="download_started")

        try:
            headers = {"User-Agent": self.settings.user_agent or "JARVIS/1.0 WebDownloader"}
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                with client.stream("GET", validated_url, headers=headers) as response:
                    if response.status_code >= 400:
                        msg = f"Remote server returned HTTP status {response.status_code}"
                        logger.error(msg, event="download_http_error")
                        return {"success": False, "error": msg, "status_code": response.status_code}

                    content_type = response.headers.get("content-type", "application/octet-stream")

                    with open(dest_path, "wb") as f:
                        for chunk in response.iter_bytes(chunk_size=65536):
                            f.write(chunk)

            size_bytes = dest_path.stat().st_size
            logger.info(
                f"File downloaded successfully to '{dest_path}' ({size_bytes} bytes)",
                event="download_completed",
                size_bytes=size_bytes,
            )

            return {
                "success": True,
                "filename": dest_path.name,
                "file_path": str(dest_path),
                "size_bytes": size_bytes,
                "content_type": content_type,
                "url": validated_url,
                "auto_executed": False,
            }
        except Exception as e:
            logger.error(f"Download failed for '{validated_url}': {e}", event="download_exception")
            if dest_path.exists() and dest_path.stat().st_size == 0:
                try:
                    dest_path.unlink()
                except Exception:
                    pass
            return {"success": False, "error": f"Download failed: {str(e)}", "url": validated_url}
