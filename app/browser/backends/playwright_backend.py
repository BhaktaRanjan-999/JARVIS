"""Playwright-based browser backend using synchronous API.

Provides real browser automation through Chromium, Firefox, or WebKit with
automatic error recovery, session isolation, and headless/headed modes.
"""

from pathlib import Path
from typing import Any, Optional
from app.browser.backends.base import BaseBrowserBackend
from app.config.settings import BrowserSettings
from app.logging import get_logger

logger = get_logger("browser.playwright")


class PlaywrightBrowserBackend(BaseBrowserBackend):
    """Production browser backend using Playwright sync_api."""

    def __init__(self, settings: Optional[BrowserSettings] = None):
        self.settings = settings or BrowserSettings()
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._is_started = False

    @property
    def name(self) -> str:
        return "playwright"

    def is_available(self) -> bool:
        """Verify playwright is importable and browser executable actually exists."""
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser_type_name = (self.settings.browser_type or "chromium").lower()
                if browser_type_name == "firefox":
                    browser_engine = p.firefox
                elif browser_type_name == "webkit":
                    browser_engine = p.webkit
                else:
                    browser_engine = p.chromium
                exec_path = getattr(browser_engine, "executable_path", None)
                if exec_path and not Path(exec_path).exists():
                    return False
            return True
        except Exception:
            return False

    def start(self) -> bool:
        if self._is_started and self._page and not self._page.is_closed():
            return True

        try:
            from playwright.sync_api import sync_playwright

            self._playwright = sync_playwright().start()

            browser_type_name = (self.settings.browser_type or "chromium").lower()
            if browser_type_name == "firefox":
                browser_engine = self._playwright.firefox
            elif browser_type_name == "webkit":
                browser_engine = self._playwright.webkit
            else:
                browser_engine = self._playwright.chromium

            # Launch browser
            self._browser = browser_engine.launch(
                headless=self.settings.headless,
                timeout=self.settings.default_timeout_ms,
            )

            # Create context with download path and user-agent
            context_options: dict[str, Any] = {
                "accept_downloads": self.settings.allow_downloads,
            }
            if self.settings.user_agent:
                context_options["user_agent"] = self.settings.user_agent

            self._context = self._browser.new_context(**context_options)
            self._page = self._context.new_page()
            self._page.set_default_timeout(self.settings.default_timeout_ms)

            self._is_started = True
            logger.info(
                f"Playwright browser started successfully (engine={browser_type_name}, headless={self.settings.headless})",
                event="playwright_started",
            )
            return True
        except Exception as e:
            logger.error(f"Failed to start Playwright browser: {e}", event="playwright_start_error")
            self.stop()
            raise RuntimeError(f"Playwright browser could not be started: {e}")

    def stop(self) -> None:
        try:
            if self._page and not self._page.is_closed():
                self._page.close()
        except Exception:
            pass

        try:
            if self._context:
                self._context.close()
        except Exception:
            pass

        try:
            if self._browser:
                self._browser.close()
        except Exception:
            pass

        try:
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass

        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None
        self._is_started = False
        logger.info("Playwright browser stopped cleanly.", event="playwright_stopped")

    def _ensure_active_page(self):
        if not self._is_started or not self._page or self._page.is_closed():
            self.start()

    def navigate(self, url: str, timeout_ms: int = 30000) -> dict[str, Any]:
        self._ensure_active_page()
        try:
            response = self._page.goto(
                url,
                timeout=timeout_ms or self.settings.page_load_timeout_ms,
                wait_until="domcontentloaded",
            )
            title = self._page.title()
            status_code = response.status if response else 200

            logger.info(f"Navigated to '{url}' (status={status_code}, title='{title}')", event="playwright_navigated")
            return {
                "success": True,
                "url": self._page.url,
                "title": title,
                "status": status_code,
            }
        except Exception as e:
            logger.error(f"Playwright navigation failed for '{url}': {e}", event="playwright_nav_error")
            raise RuntimeError(f"Navigation failed: {e}")

    def get_content(self) -> str:
        self._ensure_active_page()
        return self._page.content()

    def get_title(self) -> str:
        self._ensure_active_page()
        return self._page.title()

    def get_url(self) -> str:
        self._ensure_active_page()
        return self._page.url

    def go_back(self) -> bool:
        self._ensure_active_page()
        try:
            resp = self._page.go_back(wait_until="domcontentloaded")
            return resp is not None or bool(self._page.url)
        except Exception as e:
            logger.warning(f"Error navigating back: {e}")
            return False

    def go_forward(self) -> bool:
        self._ensure_active_page()
        try:
            resp = self._page.go_forward(wait_until="domcontentloaded")
            return resp is not None or bool(self._page.url)
        except Exception as e:
            logger.warning(f"Error navigating forward: {e}")
            return False

    def reload(self) -> bool:
        self._ensure_active_page()
        try:
            self._page.reload(wait_until="domcontentloaded")
            return True
        except Exception as e:
            logger.warning(f"Error reloading page: {e}")
            return False

    def click(self, selector_or_text: str, timeout_ms: int = 5000) -> bool:
        self._ensure_active_page()
        try:
            # Try CSS / XPath selector first, then text match locator
            if selector_or_text.startswith(("#", ".", "[", "xpath=", "//")):
                self._page.click(selector_or_text, timeout=timeout_ms)
            else:
                locator = self._page.get_by_text(selector_or_text, exact=False).first
                locator.click(timeout=timeout_ms)
            return True
        except Exception as e:
            logger.warning(f"Click failed for target '{selector_or_text}': {e}")
            return False

    def fill(self, selector_or_label: str, value: str, timeout_ms: int = 5000) -> bool:
        self._ensure_active_page()
        try:
            if selector_or_label.startswith(("#", ".", "[", "xpath=", "//")):
                self._page.fill(selector_or_label, value, timeout=timeout_ms)
            else:
                # Try label locator, then placeholder, then test id
                try:
                    self._page.get_by_label(selector_or_label).fill(value, timeout=timeout_ms)
                except Exception:
                    self._page.get_by_placeholder(selector_or_label).fill(value, timeout=timeout_ms)
            return True
        except Exception as e:
            logger.warning(f"Fill failed for target '{selector_or_label}': {e}")
            return False

    def press_key(self, key: str) -> bool:
        self._ensure_active_page()
        try:
            self._page.keyboard.press(key)
            return True
        except Exception as e:
            logger.warning(f"Key press failed for key '{key}': {e}")
            return False

    def take_screenshot(self, path: Optional[str] = None) -> bytes:
        self._ensure_active_page()
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            return self._page.screenshot(path=path)
        return self._page.screenshot()
