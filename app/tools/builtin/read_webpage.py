"""Webpage reader tool for content extraction and summarization."""

from typing import Optional, Type
from pydantic import BaseModel, Field

from app.browser.service import BrowserService
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.read_webpage")


class ReadWebpageInput(BaseModel):
    """Input parameters for ReadWebpageTool."""
    url: Optional[str] = Field(
        default=None,
        description="URL of the webpage to read. If omitted, reads the currently active browser page.",
    )
    max_chars: Optional[int] = Field(
        default=10000,
        ge=500,
        le=50000,
        description="Maximum characters of text to extract (protects context window).",
    )
    extract_links: bool = Field(
        default=True,
        description="Whether to include relevant hyperlinks extracted from the page.",
    )


class ReadWebpageTool(BaseTool):
    """Extracts clean text, headings, and links from a webpage for research and summarization."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "read_webpage"

    @property
    def description(self) -> str:
        return (
            "Read, extract, and clean the main text content, headings, and links from a webpage "
            "for summarization or research. Safe and read-only."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ReadWebpageInput

    def execute(self, params: ReadWebpageInput) -> ToolResult:
        max_chars = params.max_chars or 10000

        if params.url:
            clean_url = params.url.strip()
            logger.info(f"Reading webpage from URL: {clean_url}", event="read_webpage_url", url=clean_url)
            res = self.service.reader.read_url(clean_url, max_chars=max_chars)
        else:
            logger.info("Reading active browser page content", event="read_active_webpage")
            res = self.service.reader.read_current_page(max_chars=max_chars)

        if not res.get("success"):
            return ToolResult.fail(
                f"Could not read webpage: {res.get('error')}",
                data={"url": params.url},
            )

        data = {
            "title": res.get("title"),
            "domain": res.get("domain"),
            "url": res.get("url"),
            "retrieved_at": res.get("retrieved_at"),
            "headings": res.get("headings", []),
            "text": res.get("text", ""),
            "char_count": res.get("char_count", 0),
            "is_truncated": res.get("is_truncated", False),
        }
        if params.extract_links:
            data["links"] = res.get("links", [])

        return ToolResult.ok(
            data=data,
            message=f"Successfully extracted content from '{res.get('title')}' ({res.get('char_count')} chars).",
        )
