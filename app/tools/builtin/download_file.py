"""Download file tool for controlled downloading to the downloads directory."""

from typing import Optional, Type
from pydantic import BaseModel, Field

from app.browser.service import BrowserService
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.download_file")


class DownloadFileInput(BaseModel):
    """Input parameters for DownloadFileTool."""
    url: str = Field(..., description="Remote HTTP/HTTPS URL of the file to download.")
    filename: Optional[str] = Field(default=None, description="Optional custom target filename.")
    overwrite: bool = Field(default=False, description="Whether to overwrite existing file if name collides.")


class DownloadFileTool(BaseTool):
    """Downloads a remote file safely to the downloads directory with validation and confirmation."""

    def __init__(self, browser_service: Optional[BrowserService] = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "download_file"

    @property
    def description(self) -> str:
        return "Safely download a file from a validated URL into the controlled downloads directory."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return DownloadFileInput

    def execute(self, params: DownloadFileInput) -> ToolResult:
        logger.info(f"Download requested for URL: {params.url}", event="download_file_tool_execute", url=params.url)
        res = self.service.downloader.download(
            raw_url=params.url,
            custom_filename=params.filename,
            overwrite=params.overwrite,
        )

        if not res.get("success"):
            return ToolResult.fail(
                res.get("error", "Download failed."),
                data={"url": params.url},
            )

        return ToolResult.ok(
            data=res,
            message=f"File successfully downloaded to '{res.get('filename')}' ({res.get('size_bytes', 0)} bytes). Auto-execution is blocked.",
        )
