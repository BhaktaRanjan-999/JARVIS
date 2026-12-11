"""Controlled browser automation and web intelligence subsystem."""

from app.browser.downloader import ControlledDownloader
from app.browser.interaction import BrowserInteraction
from app.browser.manager import BrowserManager
from app.browser.navigation import BrowserNavigation
from app.browser.reader import PageReader
from app.browser.search import BaseSearchProvider, DuckDuckGoSearchProvider, MockSearchProvider, SearchResult, WebSearchEngine
from app.browser.session import BrowserSession
from app.browser.validator import URLValidationError, URLValidator

__all__ = [
    "URLValidator",
    "URLValidationError",
    "BrowserSession",
    "BrowserManager",
    "BrowserNavigation",
    "PageReader",
    "BrowserInteraction",
    "SearchResult",
    "BaseSearchProvider",
    "MockSearchProvider",
    "DuckDuckGoSearchProvider",
    "WebSearchEngine",
    "ControlledDownloader",
]
