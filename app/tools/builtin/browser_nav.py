"""Browser navigation history and page status tools."""

from typing import Type
from pydantic import BaseModel

from app.browser.service import BrowserService
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult


class EmptyBrowserInput(BaseModel):
    """Empty parameter model for parameterless browser actions."""
    pass


class BrowserBackTool(BaseTool):
    """Navigates back to the previous page in history."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "browser_back"

    @property
    def description(self) -> str:
        return "Navigate backwards in the browser page history."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyBrowserInput

    def execute(self, params: EmptyBrowserInput) -> ToolResult:
        res = self.service.navigation.back()
        if not res.get("success"):
            return ToolResult.fail(res.get("error", "Cannot navigate back."))
        return ToolResult.ok(data=res, message=res.get("message", "Navigated back."))


class BrowserForwardTool(BaseTool):
    """Navigates forward in the browser history."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "browser_forward"

    @property
    def description(self) -> str:
        return "Navigate forward in the browser page history."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyBrowserInput

    def execute(self, params: EmptyBrowserInput) -> ToolResult:
        res = self.service.navigation.forward()
        if not res.get("success"):
            return ToolResult.fail(res.get("error", "Cannot navigate forward."))
        return ToolResult.ok(data=res, message=res.get("message", "Navigated forward."))


class BrowserReloadTool(BaseTool):
    """Reloads the active page."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "browser_reload"

    @property
    def description(self) -> str:
        return "Reload the currently active webpage in the browser."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyBrowserInput

    def execute(self, params: EmptyBrowserInput) -> ToolResult:
        res = self.service.navigation.reload()
        if not res.get("success"):
            return ToolResult.fail(res.get("error", "Cannot reload page."))
        return ToolResult.ok(data=res, message=res.get("message", "Page reloaded."))


class GetPageInfoTool(BaseTool):
    """Retrieves URL and title of the currently open browser page."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "get_page_info"

    @property
    def description(self) -> str:
        return "Get URL, title, and open status of the active browser page."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyBrowserInput

    def execute(self, params: EmptyBrowserInput) -> ToolResult:
        res = self.service.navigation.get_info()
        if not res.get("success"):
            return ToolResult.fail(res.get("error", "No active browser session."))
        return ToolResult.ok(
            data=res,
            message=f"Current page: '{res.get('title')}' ({res.get('url')}).",
        )
