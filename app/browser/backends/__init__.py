"""Browser automation backends subsystem."""

from app.browser.backends.base import BaseBrowserBackend
from app.browser.backends.mock_backend import MockBrowserBackend
from app.browser.backends.playwright_backend import PlaywrightBrowserBackend
from app.config.settings import BrowserSettings
from app.logging import get_logger

logger = get_logger("browser.backends")


def create_browser_backend(settings: BrowserSettings, force_mock: bool = False) -> BaseBrowserBackend:
    """Instantiate appropriate browser backend based on settings and environment."""
    if force_mock:
        logger.info("Using MockBrowserBackend (explicitly forced)", event="backend_mock_forced")
        return MockBrowserBackend()

    # Attempt Playwright backend
    playwright_backend = PlaywrightBrowserBackend(settings)
    if playwright_backend.is_available():
        try:
            return playwright_backend
        except Exception as e:
            logger.warning(
                f"Playwright backend failed initialization ({e}). Falling back to MockBrowserBackend.",
                event="playwright_init_fallback",
            )

    logger.info("Using MockBrowserBackend fallback.", event="backend_mock_fallback")
    return MockBrowserBackend()


__all__ = [
    "BaseBrowserBackend",
    "PlaywrightBrowserBackend",
    "MockBrowserBackend",
    "create_browser_backend",
]
