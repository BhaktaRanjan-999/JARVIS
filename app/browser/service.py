"""Unified BrowserService providing access to all browser and web intelligence subsystems."""

from pathlib import Path
from typing import Optional

from app.browser.downloader import ControlledDownloader
from app.browser.interaction import BrowserInteraction
from app.browser.manager import BrowserManager
from app.browser.navigation import BrowserNavigation
from app.browser.reader import PageReader
from app.browser.search import WebSearchEngine
from app.config.settings import BrowserSettings, Settings
from app.logging import get_logger

logger = get_logger("browser.service")


class BrowserService:
    """Unified service aggregating manager, navigation, reader, interaction, search, and downloader."""

    _instance: Optional["BrowserService"] = None

    def __init__(
        self,
        settings: Optional[BrowserSettings] = None,
        base_dir: Optional[Path] = None,
        force_mock: bool = False,
    ):
        self.settings = settings or BrowserSettings()
        from app.browser.backends.mock_backend import MockBrowserBackend
        backend = MockBrowserBackend() if force_mock else None
        self.manager = BrowserManager(self.settings, backend=backend)
        self.navigation = BrowserNavigation(self.manager)
        self.reader = PageReader(self.manager, self.settings)
        self.interaction = BrowserInteraction(self.manager)
        self.search_engine = WebSearchEngine(self.settings)
        self.downloader = ControlledDownloader(self.settings, base_dir=base_dir)

    @classmethod
    def get_instance(cls, settings: Optional[BrowserSettings] = None, base_dir: Optional[Path] = None) -> "BrowserService":
        """Get or initialize singleton BrowserService instance."""
        if cls._instance is None:
            cls._instance = BrowserService(settings=settings, base_dir=base_dir)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton instance (useful for test isolation)."""
        if cls._instance:
            try:
                cls._instance.manager.close_all()
            except Exception:
                pass
            cls._instance = None


__all__ = ["BrowserService"]
