"""Browser session representing an isolated tab/page context."""

from datetime import datetime
import time
from typing import Any, Optional
import uuid

from app.browser.backends.base import BaseBrowserBackend
from app.logging import get_logger

logger = get_logger("browser.session")


class BrowserSession:
    """Manages an active browser session with lifecycle, navigation, and interaction state."""

    def __init__(self, backend: BaseBrowserBackend, session_id: Optional[str] = None):
        self.backend = backend
        self.session_id = session_id or uuid.uuid4().hex[:8]
        self.created_at = datetime.now()
        self.last_accessed_at = time.time()
        self.is_active = True

    def _touch(self):
        self.last_accessed_at = time.time()

    def navigate(self, url: str, timeout_ms: int = 30000) -> dict[str, Any]:
        """Navigate session to specified URL."""
        self._touch()
        return self.backend.navigate(url, timeout_ms=timeout_ms)

    def get_content(self) -> str:
        """Get HTML/text content of current page."""
        self._touch()
        return self.backend.get_content()

    def get_title(self) -> str:
        """Get current page title."""
        self._touch()
        return self.backend.get_title()

    def get_url(self) -> str:
        """Get current page URL."""
        self._touch()
        return self.backend.get_url()

    def go_back(self) -> bool:
        """Navigate backwards in page history."""
        self._touch()
        return self.backend.go_back()

    def go_forward(self) -> bool:
        """Navigate forwards in page history."""
        self._touch()
        return self.backend.go_forward()

    def reload(self) -> bool:
        """Reload active page."""
        self._touch()
        return self.backend.reload()

    def click(self, selector_or_text: str, timeout_ms: int = 5000) -> bool:
        """Click an element on the active page."""
        self._touch()
        return self.backend.click(selector_or_text, timeout_ms=timeout_ms)

    def fill(self, selector_or_label: str, value: str, timeout_ms: int = 5000) -> bool:
        """Fill an input field on the active page."""
        self._touch()
        return self.backend.fill(selector_or_label, value, timeout_ms=timeout_ms)

    def press_key(self, key: str) -> bool:
        """Press a keyboard key in the active page."""
        self._touch()
        return self.backend.press_key(key)

    def take_screenshot(self, path: Optional[str] = None) -> bytes:
        """Capture screenshot of the active page."""
        self._touch()
        return self.backend.take_screenshot(path=path)

    def close(self) -> None:
        """Close this session and release its page resources."""
        self.is_active = False
        logger.info(f"Browser session {self.session_id} closed.", event="session_closed", session_id=self.session_id)
