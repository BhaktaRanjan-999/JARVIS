"""Abstract interface for browser automation backends.

Provides a pluggable contract allowing interchangeable browser implementations
(e.g., Playwright, Mock, or Headless HTTP fallback).
"""

from abc import ABC, abstractmethod
from typing import Any, Optional


class BaseBrowserBackend(ABC):
    """Abstract interface for browser execution engines."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Name identifier of the backend (e.g. 'playwright', 'mock')."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if backend dependencies and drivers are operational."""
        pass

    @abstractmethod
    def start(self) -> bool:
        """Initialize the browser engine and open initial context."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Terminate browser engine and release all system resources."""
        pass

    @abstractmethod
    def navigate(self, url: str, timeout_ms: int = 30000) -> dict[str, Any]:
        """Navigate current page to URL and return result metadata."""
        pass

    @abstractmethod
    def get_content(self) -> str:
        """Retrieve rendered HTML or text content of current page."""
        pass

    @abstractmethod
    def get_title(self) -> str:
        """Retrieve title of current page."""
        pass

    @abstractmethod
    def get_url(self) -> str:
        """Retrieve active URL of current page."""
        pass

    @abstractmethod
    def go_back(self) -> bool:
        """Navigate back in browser history."""
        pass

    @abstractmethod
    def go_forward(self) -> bool:
        """Navigate forward in browser history."""
        pass

    @abstractmethod
    def reload(self) -> bool:
        """Reload the active page."""
        pass

    @abstractmethod
    def click(self, selector_or_text: str, timeout_ms: int = 5000) -> bool:
        """Click a visible DOM element by CSS selector or text match."""
        pass

    @abstractmethod
    def fill(self, selector_or_label: str, value: str, timeout_ms: int = 5000) -> bool:
        """Fill a visible form field with specified text."""
        pass

    @abstractmethod
    def press_key(self, key: str) -> bool:
        """Dispatch a keyboard keypress event to the page."""
        pass

    @abstractmethod
    def take_screenshot(self, path: Optional[str] = None) -> bytes:
        """Capture page screenshot."""
        pass
