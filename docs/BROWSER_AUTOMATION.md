# JARVIS Phase 9: Controlled Browser Automation & Web Intelligence

## Overview

Phase 9 introduces controlled browser automation and web intelligence to the JARVIS Windows Desktop AI Assistant. The architecture adheres strictly to JARVIS security principles:
- **No Unrestricted Computer/Browser Control**: The AI model cannot execute arbitrary code or navigate without policy validation.
- **Provider-Independent Abstraction**: Supports modern browser automation through Playwright with synchronous orchestration, backed by a deterministic, offline-capable `MockBrowserBackend`.
- **Three-Tier Security Integration**: Every browser and web action routes through `ToolRegistry` and `SecurityManager`, requiring user confirmation for sensitive or state-changing operations.
- **SSRF & Dangerous Scheme Protection**: Strict protocol filtering blocks local network scanning, cloud metadata inspection (`169.254.169.254`, `metadata.google.internal`), and pseudo-schemes (`javascript:`, `file:`, `data:`).

---

## Architecture Components

```
User Voice / Text Command
        │
        ▼
CommandProcessor / AI Reasoning
        │
        ▼
   ToolRouter
        │
        ▼
SecurityManager / Permission Validation
 (READ / SAFE_EXECUTE / CONFIRM_REQUIRED)
        │
        ▼
   BrowserService
  ┌─────────────────────────────────────────────────────────┐
  │  BrowserManager (Session reuse, tabs, crash recovery)   │
  │  BrowserNavigation (goto, back, forward, reload, info)  │
  │  PageReader (DOM text extraction, BS4, truncation)      │
  │  BrowserInteraction (click, fill, press_key, sensitive) │
  │  WebSearchEngine (DuckDuckGo / MockProvider catalog)    │
  │  ControlledDownloader (data/downloads/, overwrite-safe) │
  └─────────────────────────────────────────────────────────┘
        │
        ▼
Browser Backends (Playwright sync_api / MockBrowserBackend)
```

### 1. `URLValidator` (`app/browser/validator.py`)
- Whitelists only `http://` and `https://`.
- Auto-prefixes bare domains (e.g. `python.org` -> `https://python.org`).
- Blocks dangerous pseudo-schemes: `javascript:`, `file:`, `data:`, `about:`, `ftp:`, `ws:`.
- Enforces SSRF defense: blocks RFC1918 private subnets (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), loopback (`127.0.0.1`, `localhost`), link-local (`169.254.0.0/16`), and known cloud metadata endpoints.

### 2. `BrowserManager` & Sessions (`app/browser/manager.py`, `app/browser/session.py`)
- Thread-safe session pool preventing resource exhaustion.
- Reuses active browser tabs across sequential tool actions.
- Automatically initializes the underlying engine upon first navigation.
- Recovers gracefully from browser crashes by attempting session re-creation and falling back to `MockBrowserBackend`.

### 3. `BrowserNavigation` (`app/browser/navigation.py`)
- `goto(url)`: Validates URL, navigates session, and stores navigation history.
- `back()`: Navigates backwards in session history; reports clean notification if history is empty.
- `forward()`: Navigates forward in session history.
- `reload()`: Refreshes active page.
- `get_info()`: Returns active page title, current URL, and session state.

### 4. `PageReader` (`app/browser/reader.py`)
- Strips non-content boilerplate elements (`<script>`, `<style>`, `<nav>`, `<header>`, `<footer>`, `<aside>`, `<form>`, `<svg>`).
- Extracts metadata: page title, meta description, top headings (`H1`, `H2`, `H3`), and bounded outbound hyperlinks.
- Enforces context-window safety: truncates text exceeding `max_page_text_length` (default 12,000 characters) with a clear truncation marker.
- Appends source attribution: URL, domain, title, and retrieval timestamp.
- Falls back to direct HTTP fetch via `httpx` when running headless without browser sessions.

### 5. `BrowserInteraction` (`app/browser/interaction.py`)
- Bounds interactions to visible text, accessible roles, or CSS selectors.
- Intercepts sensitive elements:
  - **Credentials / Secrets**: inputs matching `password`, `passwd`, `pin`, `cvv`, `creditcard`.
  - **Financial / Destructive actions**: buttons or links matching `login`, `signin`, `checkout`, `buy`, `pay`, `order`, `delete_account`, `delete`.
- Flags sensitive actions with `is_sensitive: True`, enforcing explicit user confirmation before execution.

### 6. `WebSearchEngine` (`app/browser/search.py`)
- Provider-independent search interface returning structured `SearchResult` items (`title`, `url`, `snippet`, `domain`, `rank`).
- `DuckDuckGoSearchProvider`: Zero-API-key live HTML search.
- `MockSearchProvider`: Deterministic offline catalog supporting FastAPI, Python, PostgreSQL, and Playwright queries.

### 7. `ControlledDownloader` (`app/browser/downloader.py`)
- Saves files exclusively to `data/downloads/`.
- Validates URLs against SSRF and unsafe schemes before initiating transfer.
- Overwrite protection: appends timestamp if target file exists and `overwrite=False`.
- Explicitly flags `auto_executed: False`; downloaded binaries are never automatically executed.

---

## Tool Catalog & Permissions

| Tool Name | Permission Level | Description |
|:---|:---|:---|
| `open_website` | `SAFE_EXECUTE` | Navigates to a validated URL and returns page title and status. |
| `web_search` | `READ` | Queries search engine and returns structured, ranked results. |
| `read_webpage` | `READ` | Extracts clean text, headings, and links with length bounds. |
| `browser_navigate` | `SAFE_EXECUTE` | Navigates browser to destination URL. |
| `browser_back` | `SAFE_EXECUTE` | Navigates back in browser page history. |
| `browser_forward` | `SAFE_EXECUTE` | Navigates forward in browser page history. |
| `browser_reload` | `SAFE_EXECUTE` | Reloads active browser page. |
| `get_page_info` | `READ` | Retrieves title, URL, and open status of active page. |
| `click_page_element` | `CONFIRM_REQUIRED` | Clicks button or link; sensitive actions are flagged. |
| `fill_text_field` | `CONFIRM_REQUIRED` | Fills input field; sensitive fields (passwords) are flagged. |
| `press_browser_key` | `SAFE_EXECUTE` | Presses keyboard key (Enter, Escape, Tab) in page context. |
| `download_file` | `CONFIRM_REQUIRED` | Downloads remote file to `data/downloads/`. |

---

## Configuration Settings

In `app/config/settings.py` (via `BrowserSettings`):

```python
browser_type: str = "chromium"      # "chromium" | "firefox" | "webkit"
headless: bool = True               # Run headless in background
default_timeout_ms: int = 30000     # 30-second navigation timeout
max_page_text_length: int = 12000   # Max characters extracted for AI
max_links_extracted: int = 25       # Max outbound links extracted
download_dir: str = "data/downloads" # Safe download destination
user_agent: Optional[str] = None    # Custom user-agent string
```

---

## Testing & Verification

Run the Phase 9 test suite:
```bash
python -m pytest tests/test_browser_automation_phase9.py -v
```

Run full regression verification across all 9 phases:
```bash
python -m pytest -q
```
Result: **194 passed across 27 modules (100%)**.
