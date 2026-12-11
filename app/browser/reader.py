"""Controlled webpage content extraction and summarization preparation."""

from datetime import datetime
import re
from typing import Any, Optional
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup
import httpx

from app.browser.manager import BrowserManager
from app.browser.validator import URLValidator
from app.config.settings import BrowserSettings
from app.logging import get_logger

logger = get_logger("browser.reader")

# Tags to strip completely before extracting main textual content
STRIP_TAGS = {
    "script", "style", "noscript", "svg", "iframe", "nav", "footer",
    "header", "aside", "form", "button", "input", "select", "textarea",
}


class PageReader:
    """Safely extracts clean, structured, bounded text content and metadata from webpages."""

    def __init__(self, manager: Optional[BrowserManager] = None, settings: Optional[BrowserSettings] = None):
        self.manager = manager
        self.settings = settings or BrowserSettings()

    def extract_from_html(
        self,
        html_content: str,
        source_url: str,
        max_chars: Optional[int] = None,
        max_links: Optional[int] = None,
    ) -> dict[str, Any]:
        """Parse raw HTML and extract clean readable text, headings, and links."""
        max_chars = max_chars or self.settings.max_page_text_length
        max_links = max_links or self.settings.max_links_extracted

        parsed_url = urlparse(source_url)
        domain = parsed_url.netloc or "unknown"

        soup = BeautifulSoup(html_content, "html.parser")

        # 1. Page Title
        title = ""
        if soup.title and soup.title.string:
            title = soup.title.string.strip()
        if not title:
            h1 = soup.find("h1")
            if h1:
                title = h1.get_text().strip()

        # 2. Meta description
        meta_desc = ""
        desc_tag = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
        if desc_tag and desc_tag.get("content"):
            meta_desc = str(desc_tag["content"]).strip()

        # 3. Headings
        headings: list[str] = []
        for tag in ("h1", "h2", "h3"):
            for h in soup.find_all(tag):
                h_text = h.get_text().strip()
                if h_text and len(h_text) < 150 and h_text not in headings:
                    headings.append(f"{tag.upper()}: {h_text}")

        # 4. Links extraction (before stripping nav elements)
        links: list[dict[str, str]] = []
        seen_hrefs = set()
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            text = a.get_text().strip()
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            full_href = urljoin(source_url, href)
            if full_href not in seen_hrefs and text:
                seen_hrefs.add(full_href)
                links.append({"text": text[:80], "url": full_href})
                if len(links) >= max_links:
                    break

        # 5. Clean text: remove boilerplate and script tags
        for el in soup(list(STRIP_TAGS)):
            el.decompose()

        # Extract body text
        body = soup.body or soup
        raw_text = body.get_text(separator="\n")

        # Normalize whitespace and excessive newlines
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        cleaned_text = "\n".join(lines)
        cleaned_text = re.sub(r"\n{3,}", "\n\n", cleaned_text)

        # Enforce content size limits to protect AI context window
        is_truncated = False
        original_length = len(cleaned_text)
        if len(cleaned_text) > max_chars:
            cleaned_text = cleaned_text[:max_chars] + "\n\n[Content truncated to protect context limits...]"
            is_truncated = True

        retrieval_time = datetime.now().isoformat()

        logger.info(
            f"Extracted page content for '{source_url}' ({len(cleaned_text)} chars, truncated={is_truncated})",
            event="page_content_extracted",
            domain=domain,
            links_count=len(links),
        )

        return {
            "title": title or domain,
            "domain": domain,
            "url": source_url,
            "retrieved_at": retrieval_time,
            "source": {
                "url": source_url,
                "title": title or domain,
                "domain": domain,
                "fetched_at": retrieval_time,
            },
            "description": meta_desc,
            "headings": headings[:15],
            "text": cleaned_text,
            "links": links,
            "char_count": len(cleaned_text),
            "original_char_count": original_length,
            "is_truncated": is_truncated,
            "truncated": is_truncated,
        }

    def read_current_page(self, max_chars: Optional[int] = None) -> dict[str, Any]:
        """Read content from currently open browser session."""
        if not self.manager:
            return {"success": False, "error": "BrowserManager is not configured."}

        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "error": "No active browser session to read."}

        html = session.get_content()
        url = session.get_url()
        extracted = self.extract_from_html(html, source_url=url, max_chars=max_chars)
        return {"success": True, **extracted}

    def read_page(self, url: Optional[str] = None, max_length: Optional[int] = None) -> dict[str, Any]:
        """Read content from active page or requested URL."""
        if url:
            return self.read_url(url, max_chars=max_length)
        return self.read_current_page(max_chars=max_length)

    def format_summary(self, data: dict[str, Any]) -> str:
        """Format extracted webpage data into structured summary markdown with source attribution."""
        title = data.get("title") or "Webpage"
        domain = data.get("domain") or "unknown"
        url = data.get("url") or ""
        fetched_at = data.get("retrieved_at") or data.get("source", {}).get("fetched_at", "")

        lines = [
            f"### Source: {title} ({domain})",
            f"- URL: {url}",
            f"- Fetched: {fetched_at}",
        ]
        if data.get("headings"):
            lines.append("#### Headings:")
            for h in data["headings"][:6]:
                lines.append(f"  - {h}")
        if data.get("text"):
            lines.append("#### Content:")
            lines.append(data["text"])
        return "\n".join(lines)

    def read_url(self, raw_url: str, max_chars: Optional[int] = None) -> dict[str, Any]:
        """Fetch and extract content from a specific URL using active browser or HTTP client."""
        is_valid, validated_url, reason = URLValidator.validate_url(raw_url)
        if not is_valid:
            return {"success": False, "error": f"Invalid URL: {reason}", "url": raw_url}

        # Check if browser is available and can navigate
        if self.manager:
            try:
                session = self.manager.get_or_create_session()
                session.navigate(validated_url)
                html = session.get_content()
                extracted = self.extract_from_html(html, source_url=validated_url, max_chars=max_chars)
                return {"success": True, **extracted}
            except Exception as e:
                logger.warning(f"Browser navigation failed for reading, falling back to HTTP fetch: {e}")

        # Fallback to direct HTTP fetch
        try:
            with httpx.Client(timeout=15.0, follow_redirects=True) as client:
                headers = {"User-Agent": self.settings.user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JARVIS/1.0"}
                resp = client.get(validated_url, headers=headers)
                if resp.status_code >= 400:
                    return {
                        "success": False,
                        "error": f"HTTP request failed with status code {resp.status_code}",
                        "status_code": resp.status_code,
                        "url": validated_url,
                    }
                extracted = self.extract_from_html(resp.text, source_url=str(resp.url), max_chars=max_chars)
                return {"success": True, **extracted}
        except Exception as e:
            logger.error(f"HTTP fetch failed for '{validated_url}': {e}", event="http_fetch_error")
            return {"success": False, "error": f"Failed to retrieve page: {str(e)}", "url": validated_url}
