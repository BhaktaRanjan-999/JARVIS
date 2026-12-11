"""Open website tool for launching or navigating to a validated URL."""

from typing import Type
from pydantic import BaseModel, Field

from app.browser.service import BrowserService
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.open_website")


class OpenWebsiteInput(BaseModel):
    """Input parameters for OpenWebsiteTool."""
    url: str = Field(..., description="Destination website URL to open (e.g. 'https://fastapi.tiangolo.com')")


class OpenWebsiteTool(BaseTool):
    """Opens a validated website in the browser and returns structured page information."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "open_website"

    @property
    def description(self) -> str:
        return "Open a website URL in the browser and return page metadata (title, URL, status)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return OpenWebsiteInput

    def execute(self, params: OpenWebsiteInput) -> ToolResult:
        logger.info(f"Opening website: {params.url}", event="open_website_requested", url=params.url)
        res = self.service.navigation.goto(params.url)

        if not res.get("success"):
            return ToolResult.fail(
                f"Failed to open website '{params.url}': {res.get('error')}",
                data={"url": params.url},
            )

        return ToolResult.ok(
            data={
                "url": res.get("url"),
                "title": res.get("title"),
                "status": res.get("status", 200),
            },
            message=f"Opened '{res.get('title', params.url)}' ({res.get('url')}).",
        )
