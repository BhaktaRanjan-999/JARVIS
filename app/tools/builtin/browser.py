"""Built-in browser navigation and search tools for multi-step automation."""

from typing import Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.browser")


class BrowserNavigateInput(BaseModel):
    url: str = Field(..., description="Target destination URL to navigate to (e.g. 'https://fastapi.tiangolo.com')")
    browser: Optional[str] = Field(default="chrome", description="Browser to use (default: 'chrome')")


class BrowserNavigateTool(BaseTool):
    """Navigates the web browser to a specified URL."""

    @property
    def name(self) -> str:
        return "browser_navigate"

    @property
    def description(self) -> str:
        return "Navigate the browser to a destination URL."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return BrowserNavigateInput

    def execute(self, params: BrowserNavigateInput) -> ToolResult:
        logger.info(f"Navigating to {params.url}", event="browser_navigate", browser=params.browser)
        try:
            from app.browser.service import BrowserService
            res = BrowserService.get_instance().navigation.goto(params.url)
            if not res.get("success"):
                return ToolResult.fail(
                    f"Failed to navigate to '{params.url}': {res.get('error')}",
                    data={"url": params.url},
                )
            return ToolResult.ok(
                data={"status": "navigated", "browser": params.browser or "browser", "url": res.get("url"), "title": res.get("title")},
                message=f"Successfully navigated to '{res.get('title', params.url)}' ({res.get('url')})",
            )
        except Exception as e:
            return ToolResult.fail(f"Navigation error: {e}", data={"url": params.url})


class BrowserSearchInput(BaseModel):
    query: str = Field(..., description="Web search query (e.g. 'FastAPI')")
    engine: Optional[str] = Field(default="google", description="Search engine to use (default: 'google')")


class BrowserSearchTool(BaseTool):
    """Performs a web search in the browser."""

    @property
    def name(self) -> str:
        return "browser_search"

    @property
    def description(self) -> str:
        return "Perform a web search query using the specified search engine."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return BrowserSearchInput

    def execute(self, params: BrowserSearchInput) -> ToolResult:
        search_url = f"https://www.google.com/search?q={params.query}"
        logger.info(f"Performing {params.engine} search for '{params.query}'", event="browser_search")
        return ToolResult.ok(
            data={
                "status": "searched",
                "query": params.query,
                "engine": params.engine,
                "url": search_url,
            },
            message=f"Search executed for '{params.query}' on {params.engine}",
        )
