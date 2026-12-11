"""Web search tool providing structured web intelligence."""

from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.browser.service import BrowserService
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.web_search")


class WebSearchInput(BaseModel):
    """Input parameters for WebSearchTool."""
    query: str = Field(..., description="Search query string (e.g. 'FastAPI JWT authentication', 'PostgreSQL 16')")
    limit: Optional[int] = Field(default=5, ge=1, le=20, description="Maximum number of search results to return")


class WebSearchTool(BaseTool):
    """Searches the web and returns structured results with title, URL, snippet, and domain."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "web_search"

    @property
    def description(self) -> str:
        return (
            "Search the web using a search engine and return structured results "
            "(title, URL, snippet, domain, and rank). Safe and read-only."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return WebSearchInput

    def execute(self, params: WebSearchInput) -> ToolResult:
        query_text = params.query.strip()
        if not query_text:
            return ToolResult.fail("Search query cannot be empty.")

        logger.info(f"Executing web search for: '{query_text}'", event="web_search_start", query=query_text)
        results = self.service.search_engine.search(query_text, limit=params.limit or 5)

        results_data = [r.model_dump() for r in results]
        return ToolResult.ok(
            data={
                "query": query_text,
                "count": len(results_data),
                "results": results_data,
            },
            message=f"Found {len(results_data)} web search result(s) for '{query_text}'.",
        )
