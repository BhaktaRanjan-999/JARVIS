"""Mock browser backend for deterministic offline testing and resilient fallback."""

from typing import Any, Optional
from app.browser.backends.base import BaseBrowserBackend
from app.logging import get_logger

logger = get_logger("browser.mock")

DEFAULT_MOCK_PAGES: dict[str, dict[str, Any]] = {
    "https://example.com": {
        "title": "Example Domain",
        "content": (
            "<html><head><title>Example Domain</title></head><body>"
            "<h1>Example Domain</h1>"
            "<p>This domain is for use in illustrative examples in documents.</p>"
            "<a href='https://www.iana.org/domains/example'>More information...</a>"
            "</body></html>"
        ),
    },
    "https://fastapi.tiangolo.com": {
        "title": "FastAPI",
        "content": (
            "<html><head><title>FastAPI</title></head><body>"
            "<h1>FastAPI framework, high performance, easy to learn, fast to code</h1>"
            "<p>FastAPI is a modern, fast (high-performance), web framework for building APIs with Python.</p>"
            "<a href='https://fastapi.tiangolo.com/tutorial/'>Tutorial - User Guide</a>"
            "</body></html>"
        ),
    },
    "https://docs.python.org": {
        "title": "Python Documentation",
        "content": (
            "<html><head><title>Python Documentation</title></head><body>"
            "<h1>3.13 Documentation</h1>"
            "<p>Welcome! This is the official documentation for Python 3.13.</p>"
            "<a href='https://docs.python.org/3/tutorial/index.html'>The Python Tutorial</a>"
            "</body></html>"
        ),
    },
    "https://www.youtube.com": {
        "title": "YouTube",
        "content": "<html><head><title>YouTube</title></head><body><h1>YouTube</h1><p>Enjoy the videos and music you love.</p></body></html>",
    },
    "https://www.openai.com": {
        "title": "OpenAI",
        "content": "<html><head><title>OpenAI</title></head><body><h1>Creating safe AGI that benefits all of humanity</h1></body></html>",
    },
}


class MockBrowserBackend(BaseBrowserBackend):
    """Deterministic offline browser backend simulating DOM, history, and user interactions."""

    def __init__(self):
        self._is_running = False
        self._current_url = "about:blank"
        self._current_title = ""
        self._current_content = ""
        self._history_back: list[tuple[str, str, str]] = []
        self._history_forward: list[tuple[str, str, str]] = []
        self._custom_pages: dict[str, dict[str, Any]] = {}
        self._injected_error: Optional[Exception] = None
        self._last_interaction: Optional[dict[str, Any]] = None

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return True

    def set_injected_error(self, error: Optional[Exception]) -> None:
        """Inject an exception to simulate network or crash failures."""
        self._injected_error = error

    def set_custom_page(self, url: str, title: str, content: str) -> None:
        """Register custom HTML content for a specific URL."""
        self._custom_pages[url.rstrip("/")] = {"title": title, "content": content}

    def get_last_interaction(self) -> Optional[dict[str, Any]]:
        return self._last_interaction

    def start(self) -> bool:
        if self._injected_error:
            err = self._injected_error
            self._injected_error = None
            raise err

        self._is_running = True
        self._current_url = "about:blank"
        self._current_title = ""
        self._current_content = ""
        logger.info("Mock browser backend started.", event="mock_browser_started")
        return True

    def stop(self) -> None:
        self._is_running = False
        self._history_back.clear()
        self._history_forward.clear()
        logger.info("Mock browser backend stopped.", event="mock_browser_stopped")

    def navigate(self, url: str, timeout_ms: int = 30000) -> dict[str, Any]:
        if not self._is_running:
            self.start()

        if self._injected_error:
            err = self._injected_error
            self._injected_error = None
            raise err

        # Save to back history if we already had a page loaded
        if self._current_url and self._current_url != "about:blank":
            self._history_back.append((self._current_url, self._current_title, self._current_content))
            self._history_forward.clear()

        clean_url = url.rstrip("/")
        # Look up in custom pages, then default mock catalog
        page_data = self._custom_pages.get(clean_url) or DEFAULT_MOCK_PAGES.get(clean_url)

        if not page_data:
            # Generate synthetic realistic page for unknown URLs
            domain = clean_url.split("://")[-1].split("/")[0]
            page_data = {
                "title": f"{domain} - Webpage",
                "content": (
                    f"<html><head><title>{domain}</title></head><body>"
                    f"<h1>Welcome to {domain}</h1>"
                    f"<p>Simulated webpage content for {url}. Fast and secure.</p>"
                    f"<a href='{url}/about'>About {domain}</a>"
                    f"</body></html>"
                ),
            }

        self._current_url = url
        self._current_title = page_data["title"]
        self._current_content = page_data["content"]

        logger.info(f"Mock browser navigated to '{url}' ({self._current_title})", event="mock_browser_navigated")
        return {
            "success": True,
            "url": self._current_url,
            "title": self._current_title,
            "status": 200,
        }

    def get_content(self) -> str:
        return self._current_content

    def get_title(self) -> str:
        return self._current_title

    def get_url(self) -> str:
        return self._current_url

    def go_back(self) -> bool:
        if not self._history_back:
            return False
        # Push current to forward stack
        self._history_forward.append((self._current_url, self._current_title, self._current_content))
        # Pop from back stack
        self._current_url, self._current_title, self._current_content = self._history_back.pop()
        logger.info(f"Mock browser navigated back to '{self._current_url}'", event="mock_browser_back")
        return True

    def go_forward(self) -> bool:
        if not self._history_forward:
            return False
        # Push current to back stack
        self._history_back.append((self._current_url, self._current_title, self._current_content))
        # Pop from forward stack
        self._current_url, self._current_title, self._current_content = self._history_forward.pop()
        logger.info(f"Mock browser navigated forward to '{self._current_url}'", event="mock_browser_forward")
        return True

    def reload(self) -> bool:
        logger.info(f"Mock browser reloaded '{self._current_url}'", event="mock_browser_reload")
        return True

    def click(self, selector_or_text: str, timeout_ms: int = 5000) -> bool:
        if self._injected_error:
            err = self._injected_error
            self._injected_error = None
            raise err
        self._last_interaction = {"action": "click", "target": selector_or_text}
        logger.info(f"Mock browser clicked element '{selector_or_text}'", event="mock_browser_click")
        return True

    def fill(self, selector_or_label: str, value: str, timeout_ms: int = 5000) -> bool:
        if self._injected_error:
            err = self._injected_error
            self._injected_error = None
            raise err
        # Redact value in logs if selector hints at sensitive content
        is_sensitive = any(kw in selector_or_label.lower() for kw in ["password", "secret", "token", "cvv"])
        log_val = "[REDACTED]" if is_sensitive else value
        self._last_interaction = {"action": "fill", "target": selector_or_label, "value": value}
        logger.info(f"Mock browser filled element '{selector_or_label}' with '{log_val}'", event="mock_browser_fill")
        return True

    def press_key(self, key: str) -> bool:
        self._last_interaction = {"action": "press_key", "key": key}
        logger.info(f"Mock browser pressed key '{key}'", event="mock_browser_key")
        return True

    def take_screenshot(self, path: Optional[str] = None) -> bytes:
        # Minimal valid 1x1 PNG bytes for testing
        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05"
            b"\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        if path:
            from pathlib import Path
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(png_bytes)
        return png_bytes
