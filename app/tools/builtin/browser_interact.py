"""Controlled DOM interaction tools with sensitive-action protection."""

from typing import Optional, Type
from pydantic import BaseModel, Field

from app.browser.service import BrowserService
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult


class ClickElementInput(BaseModel):
    """Input parameters for ClickPageElementTool."""
    target: str = Field(..., description="Visible button text, link text, or CSS selector to click")
    timeout_ms: Optional[int] = Field(default=5000, description="Click timeout in milliseconds")


class ClickPageElementTool(BaseTool):
    """Clicks a DOM element on the active page with sensitive-action detection."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "click_page_element"

    @property
    def description(self) -> str:
        return (
            "Click a button, link, or clickable element on the active webpage by text or CSS selector. "
            "Requires user confirmation. Sensitive actions (purchases, account changes) are protected."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ClickElementInput

    def execute(self, params: ClickElementInput) -> ToolResult:
        res = self.service.interaction.click(params.target, timeout_ms=params.timeout_ms or 5000)
        if not res.get("success"):
            if res.get("is_sensitive"):
                return ToolResult.fail(
                    f"Sensitive action detected: {res.get('error')}",
                    metadata={"is_sensitive": True},
                )
            return ToolResult.fail(res.get("error", f"Could not click '{params.target}'."))

        return ToolResult.ok(data=res, message=res.get("message", f"Clicked '{params.target}'."))


class FillFieldInput(BaseModel):
    """Input parameters for FillTextFieldTool."""
    target: str = Field(..., description="Input label, placeholder text, or CSS selector to target")
    value: str = Field(..., description="Text value to enter into the field")
    timeout_ms: Optional[int] = Field(default=5000, description="Fill timeout in milliseconds")


class FillTextFieldTool(BaseTool):
    """Fills text into a visible input field on the active webpage."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "fill_text_field"

    @property
    def description(self) -> str:
        return (
            "Enter text into an input field on the active webpage by label or selector. "
            "Requires confirmation. Sensitive inputs (passwords, credit cards) are protected."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return FillFieldInput

    def execute(self, params: FillFieldInput) -> ToolResult:
        res = self.service.interaction.fill(params.target, value=params.value, timeout_ms=params.timeout_ms or 5000)
        if not res.get("success"):
            if res.get("is_sensitive"):
                return ToolResult.fail(
                    f"Sensitive input detected: {res.get('error')}",
                    metadata={"is_sensitive": True},
                )
            return ToolResult.fail(res.get("error", f"Could not fill '{params.target}'."))

        return ToolResult.ok(data=res, message=res.get("message", f"Entered text into '{params.target}'."))


class PressKeyInput(BaseModel):
    """Input parameters for PressBrowserKeyTool."""
    key: str = Field(..., description="Key to press (e.g. 'Enter', 'Escape', 'Tab', 'ArrowDown')")


class PressBrowserKeyTool(BaseTool):
    """Dispatches a keyboard key event to the active browser webpage."""

    def __init__(self, browser_service: BrowserService = None):
        self._service = browser_service

    @property
    def service(self) -> BrowserService:
        return self._service or BrowserService.get_instance()

    @property
    def name(self) -> str:
        return "press_browser_key"

    @property
    def description(self) -> str:
        return "Press a keyboard key (such as Enter, Tab, Escape) on the active webpage."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return PressKeyInput

    def execute(self, params: PressKeyInput) -> ToolResult:
        res = self.service.interaction.press_key(params.key)
        if not res.get("success"):
            return ToolResult.fail(res.get("error", f"Could not press key '{params.key}'."))
        return ToolResult.ok(data=res, message=res.get("message", f"Pressed key '{params.key}'."))
