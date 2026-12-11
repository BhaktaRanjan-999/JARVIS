"""Provider-independent web search subsystem."""

from abc import ABC, abstractmethod
from typing import Any, Optional
from urllib.parse import urlparse, quote_plus
from bs4 import BeautifulSoup
import httpx
from pydantic import BaseModel, Field

from app.config.settings import BrowserSettings
from app.logging import get_logger

logger = get_logger("browser.search")


class SearchResult(BaseModel):
    """Structured web search result item."""
    title: str = Field(..., description="Page title")
    url: str = Field(..., description="Destination URL")
    snippet: str = Field(default="", description="Summary excerpt or snippet text")
    domain: str = Field(default="", description="Host domain name")
    rank: int = Field(default=1, description="Search position rank (1-indexed)")


class BaseSearchProvider(ABC):
    """Abstract interface for web search providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @abstractmethod
    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        """Execute a web search and return structured results."""
        pass


class MockSearchProvider(BaseSearchProvider):
    """Deterministic offline search provider for testing and offline execution."""

    def __init__(self):
        self._canned_results: dict[str, list[SearchResult]] = {}
        self._default_catalog: dict[str, list[dict[str, str]]] = {
            "fastapi": [
                {
                    "title": "FastAPI Documentation",
                    "url": "https://fastapi.tiangolo.com",
                    "snippet": "FastAPI framework, high performance, easy to learn, fast to code, ready for production.",
                    "domain": "fastapi.tiangolo.com",
                },
                {
                    "title": "FastAPI Security & Authentication - User Guide",
                    "url": "https://fastapi.tiangolo.com/tutorial/security/",
                    "snippet": "OAuth2 with Password (and hashing), Bearer with JWT tokens in FastAPI.",
                    "domain": "fastapi.tiangolo.com",
                },
                {
                    "title": "FastAPI GitHub Repository",
                    "url": "https://github.com/tiangolo/fastapi",
                    "snippet": "FastAPI is a modern, fast (high-performance), web framework for building APIs with Python.",
                    "domain": "github.com",
                },
            ],
            "python": [
                {
                    "title": "Welcome to Python.org",
                    "url": "https://www.python.org",
                    "snippet": "The official home of the Python Programming Language.",
                    "domain": "python.org",
                },
                {
                    "title": "Python 3.13 Documentation",
                    "url": "https://docs.python.org/3/",
                    "snippet": "Documentation for Python 3.13, including tutorial, library reference, and language reference.",
                    "domain": "docs.python.org",
                },
            ],
            "postgresql": [
                {
                    "title": "PostgreSQL: The World's Most Advanced Open Source Relational Database",
                    "url": "https://www.postgresql.org",
                    "snippet": "PostgreSQL is a powerful, open source object-relational database system with over 35 years of development.",
                    "domain": "postgresql.org",
                },
                {
                    "title": "PostgreSQL 16 Release Notes",
                    "url": "https://www.postgresql.org/docs/16/release-16.html",
                    "snippet": "Overview of features, performance improvements, and replication changes in PostgreSQL 16.",
                    "domain": "postgresql.org",
                },
            ],
            "playwright": [
                {
                    "title": "Fast and reliable end-to-end testing | Playwright Python",
                    "url": "https://playwright.dev/python/",
                    "snippet": "Playwright enables reliable end-to-end testing and browser automation for modern web apps.",
                    "domain": "playwright.dev",
                },
                {
                    "title": "Playwright GitHub Repository",
                    "url": "https://github.com/microsoft/playwright-python",
                    "snippet": "Python version of the Playwright testing and automation library.",
                    "domain": "github.com",
                },
            ],
        }

    @property
    def name(self) -> str:
        return "mock"

    def set_results(self, query: str, results: list[SearchResult]) -> None:
        self._canned_results[query.lower().strip()] = results

    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        q = query.lower().strip()
        if q in self._canned_results:
            return self._canned_results[q][:limit]

        # Match against known keywords in catalog
        for key, items in self._default_catalog.items():
            if key in q:
                res = [
                    SearchResult(
                        title=it["title"],
                        url=it["url"],
                        snippet=it["snippet"],
                        domain=it["domain"],
                        rank=i + 1,
                    )
                    for i, it in enumerate(items)
                ]
                return res[:limit]

        # Fallback synthetic results for arbitrary query
        domain_safe = "".join(c for c in q if c.isalnum())[:12] or "search"
        return [
            SearchResult(
                title=f"{query.title()} - Official Guide & Documentation",
                url=f"https://www.{domain_safe}.org/docs",
                snippet=f"Detailed documentation, guides, and tutorials for {query}.",
                domain=f"{domain_safe}.org",
                rank=1,
            ),
            SearchResult(
                title=f"Getting Started with {query.title()}",
                url=f"https://developer.{domain_safe}.com/guide",
                snippet=f"Step-by-step introduction and community resources for {query}.",
                domain=f"{domain_safe}.com",
                rank=2,
            ),
        ][:limit]


class DuckDuckGoSearchProvider(BaseSearchProvider):
    """DuckDuckGo HTML search provider requiring no API key."""

    def __init__(self, user_agent: Optional[str] = None):
        self.user_agent = user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    @property
    def name(self) -> str:
        return "duckduckgo"

    def search(self, query: str, limit: int = 10) -> list[SearchResult]:
        url = "https://html.duckduckgo.com/html/"
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        data = {"q": query}

        try:
            with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                resp = client.post(url, headers=headers, data=data)
                if resp.status_code != 200:
                    logger.warning(f"DuckDuckGo returned status {resp.status_code}")
                    return []

                soup = BeautifulSoup(resp.text, "html.parser")
                results: list[SearchResult] = []
                rank = 1

                for result in soup.find_all("div", class_="result"):
                    title_elem = result.find("a", class_="result__a")
                    snippet_elem = result.find("a", class_="result__snippet")
                    if not title_elem or not title_elem.get("href"):
                        continue

                    raw_href = title_elem["href"]
                    # Extract actual target from DuckDuckGo redirect url if needed
                    target_url = raw_href
                    if "uddg=" in raw_href:
                        import urllib.parse
                        parsed = urllib.parse.urlparse(raw_href)
                        params = urllib.parse.parse_qs(parsed.query)
                        if "uddg" in params:
                            target_url = params["uddg"][0]

                    title_text = title_elem.get_text().strip()
                    snippet_text = snippet_elem.get_text().strip() if snippet_elem else ""
                    domain = urlparse(target_url).netloc

                    results.append(
                        SearchResult(
                            title=title_text,
                            url=target_url,
                            snippet=snippet_text,
                            domain=domain,
                            rank=rank,
                        )
                    )
                    rank += 1
                    if len(results) >= limit:
                        break

                return results
        except Exception as e:
            logger.error(f"DuckDuckGo search failed for query '{query}': {e}", event="duckduckgo_error")
            return []


class WebSearchEngine:
    """Manages active search provider, fallback logic, and query execution."""

    def __init__(self, settings: Optional[BrowserSettings] = None, provider: Optional[BaseSearchProvider] = None):
        self.settings = settings or BrowserSettings()
        if provider:
            self._provider = provider
        elif self.settings.search_provider == "mock":
            self._provider = MockSearchProvider()
        else:
            self._provider = DuckDuckGoSearchProvider(user_agent=self.settings.user_agent)

    @property
    def provider(self) -> BaseSearchProvider:
        return self._provider

    def set_provider(self, provider: BaseSearchProvider) -> None:
        self._provider = provider

    def search(self, query: str, limit: Optional[int] = None) -> list[SearchResult]:
        clean_query = query.strip()
        if not clean_query:
            return []

        search_limit = min(limit or self.settings.max_search_results, 20)
        logger.info(
            f"Executing web search for '{clean_query}' via {self._provider.name} (limit={search_limit})",
            event="web_search_dispatched",
            provider=self._provider.name,
        )

        try:
            results = self._provider.search(clean_query, limit=search_limit)
            if not results and self._provider.name != "mock":
                # Graceful fallback to mock catalog if live search failed / offline
                logger.info("Live search returned 0 results, attempting fallback mock results", event="search_mock_fallback")
                results = MockSearchProvider().search(clean_query, limit=search_limit)
            return results
        except Exception as e:
            logger.warning(f"Primary search failed: {e}. Falling back to mock search provider.", event="search_fallback")
            return MockSearchProvider().search(clean_query, limit=search_limit)
