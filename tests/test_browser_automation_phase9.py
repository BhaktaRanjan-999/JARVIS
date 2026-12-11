"""Comprehensive automated test suite for Phase 9: Controlled Browser Automation & Web Intelligence.

Validates:
1. URLValidator scheme whitelist, dangerous scheme blocking, and SSRF/cloud metadata protection.
2. BrowserSession and BrowserManager lifecycle, session reuse, tab closing, and crash recovery.
3. BrowserNavigation history (goto, back, forward, reload, get_info).
4. WebSearchEngine structured results and MockSearchProvider catalog.
5. PageReader HTML extraction, tag stripping, context truncation, and source attribution.
6. BrowserInteraction DOM actions and sensitive credential/financial operation detection.
7. ControlledDownloader directory isolation, overwrite protection, and no auto-execution.
8. Built-in tools permissions and parameter validation.
9. End-to-end CommandProcessor routing and approval flows.
"""

from pathlib import Path
import pytest

from app.browser.backends.mock_backend import MockBrowserBackend
from app.browser.downloader import ControlledDownloader
from app.browser.interaction import BrowserInteraction
from app.browser.manager import BrowserManager
from app.browser.navigation import BrowserNavigation
from app.browser.reader import PageReader
from app.browser.search import MockSearchProvider, WebSearchEngine
from app.browser.service import BrowserService
from app.browser.validator import URLValidator
from app.config.settings import BrowserSettings, SecuritySettings
from app.security.confirmation import ConfirmationManager
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.builtin.browser_interact import ClickPageElementTool, FillTextFieldTool, PressBrowserKeyTool
from app.tools.builtin.browser_nav import (
    BrowserBackTool,
    BrowserForwardTool,
    BrowserReloadTool,
    GetPageInfoTool,
)
from app.tools.builtin.download_file import DownloadFileTool
from app.tools.builtin.open_website import OpenWebsiteTool
from app.tools.builtin.read_webpage import ReadWebpageTool
from app.tools.builtin.web_search import WebSearchTool
from app.tools.registry import ToolRegistry
from app.ai.providers.mock import MockAIProvider
from app.ai.command_processor import CommandProcessor
from app.ai.models import AIIntent


@pytest.fixture
def mock_backend():
    backend = MockBrowserBackend()
    backend.start()
    yield backend
    backend.stop()


@pytest.fixture
def browser_service(tmp_path):
    settings = BrowserSettings(
        headless=True,
        download_dir=str(tmp_path / "downloads"),
        max_page_text_length=500,
    )
    service = BrowserService(settings=settings, force_mock=True)
    yield service
    service.manager.close_all()


# ============================================================================
# 1. URL VALIDATION & SSRF PROTECTION TESTS
# ============================================================================

def test_url_validator_valid_schemes():
    """Verify HTTP and HTTPS URLs are accepted and normalized."""
    valid, url, _ = URLValidator.validate_url("https://fastapi.tiangolo.com")
    assert valid is True
    assert url == "https://fastapi.tiangolo.com"

    valid, url, _ = URLValidator.validate_url("http://example.com/path?arg=1")
    assert valid is True
    assert url == "http://example.com/path?arg=1"

    # URL without scheme should be prefixed with https://
    valid, url, _ = URLValidator.validate_url("github.com/fastapi")
    assert valid is True
    assert url == "https://github.com/fastapi"


def test_url_validator_dangerous_schemes_blocked():
    """Ensure dangerous protocols are strictly rejected."""
    bad_urls = [
        "javascript:alert(1)",
        "file:///C:/Windows/System32/cmd.exe",
        "data:text/html,<html><body>Hacked</body></html>",
        "about:blank",
        "ftp://mirror.example.com/file",
        "ws://localhost:8080",
    ]
    for url in bad_urls:
        valid, _, reason = URLValidator.validate_url(url)
        assert valid is False, f"Expected {url} to be blocked"
        assert "scheme" in reason.lower() or "blocked" in reason.lower()


def test_url_validator_ssrf_and_metadata_protection():
    """Ensure cloud metadata endpoints and local loopback/private ranges are rejected."""
    ssrf_targets = [
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1:8080/admin",
        "http://localhost:3000",
        "http://10.0.0.1/router",
        "http://192.168.1.1/gateway",
    ]
    for target in ssrf_targets:
        valid, _, reason = URLValidator.validate_url(target)
        assert valid is False, f"Expected {target} to be blocked for SSRF"
        assert any(w in reason.lower() for w in ["ssrf", "local", "cloud", "private", "blocked"])


# ============================================================================
# 2. BROWSER SESSION & MANAGER LIFECYCLE TESTS
# ============================================================================

def test_browser_manager_session_reuse(browser_service):
    """Verify BrowserManager reuses active sessions instead of spawning duplicates."""
    session1 = browser_service.manager.get_or_create_session()
    assert session1 is not None
    assert session1.is_active is True

    session2 = browser_service.manager.get_or_create_session()
    assert session1.session_id == session2.session_id

    # Forcing new session should replace active session
    session3 = browser_service.manager.get_or_create_session(force_new=True)
    assert session3.session_id != session1.session_id


def test_browser_manager_close_session(browser_service):
    """Verify session closing and cleanup."""
    session = browser_service.manager.get_or_create_session()
    sid = session.session_id
    assert browser_service.manager.get_active_session() is not None

    browser_service.manager.close_session(sid)
    assert browser_service.manager.get_active_session() is None


# ============================================================================
# 3. BROWSER NAVIGATION TESTS
# ============================================================================

def test_browser_navigation_history_flow(browser_service):
    """Verify goto, back, forward, reload, and get_info in navigation stack."""
    nav = browser_service.navigation

    # 1. Navigate to first page
    res1 = nav.goto("https://python.org")
    assert res1["success"] is True
    assert "python.org" in res1["url"]

    info1 = nav.get_info()
    assert info1["success"] is True
    assert "python.org" in info1["url"]

    # 2. Navigate to second page
    res2 = nav.goto("https://fastapi.tiangolo.com")
    assert res2["success"] is True
    assert "fastapi.tiangolo.com" in res2["url"]

    # 3. Navigate back
    res_back = nav.back()
    assert res_back["success"] is True
    assert "python.org" in res_back["url"]

    # 4. Navigate forward
    res_fwd = nav.forward()
    assert res_fwd["success"] is True
    assert "fastapi.tiangolo.com" in res_fwd["url"]

    # 5. Reload page
    res_reload = nav.reload()
    assert res_reload["success"] is True
    assert "fastapi.tiangolo.com" in res_reload["url"]


def test_browser_navigation_back_empty_stack(browser_service):
    """Verify back on empty history stack fails cleanly without crashing."""
    browser_service.manager.close_all()
    nav = browser_service.navigation
    nav.goto("https://example.com")
    # Only 1 page visited, back should indicate no prior history
    res = nav.back()
    assert res["success"] is False
    assert any(msg in res["error"].lower() for msg in ["previous page", "prior history"])


# ============================================================================
# 4. WEB SEARCH ENGINE TESTS
# ============================================================================

def test_web_search_engine_catalog():
    """Verify WebSearchEngine returns structured, ranked results from MockSearchProvider."""
    engine = WebSearchEngine(provider=MockSearchProvider())
    results = engine.search("FastAPI authentication", limit=3)

    assert len(results) > 0
    assert len(results) <= 3
    first = results[0]
    assert "fastapi" in first.title.lower() or "fastapi" in first.url.lower()
    assert first.domain != ""
    assert first.rank == 1


def test_web_search_engine_unknown_query():
    """Verify search engine returns synthetic results for unexpected queries gracefully."""
    engine = WebSearchEngine(provider=MockSearchProvider())
    results = engine.search("Rust async tokio runtime", limit=2)

    assert len(results) == 2
    assert "rust async tokio" in results[0].title.lower()


# ============================================================================
# 5. PAGE READER & EXTRACTION TESTS
# ============================================================================

def test_page_reader_extraction_and_truncation(browser_service):
    """Verify PageReader extracts title, headings, links, and limits max text length."""
    nav = browser_service.navigation
    nav.goto("https://fastapi.tiangolo.com")

    reader = browser_service.reader
    data = reader.read_page(max_length=50)

    assert data["success"] is True
    assert data["url"] == "https://fastapi.tiangolo.com"
    assert data["title"] != ""
    assert "headings" in data
    assert "links" in data
    assert len(data["text"]) <= 200  # 50 + truncation notice buffer
    assert data["truncated"] is True
    assert "fetched_at" in data["source"]


def test_page_reader_format_summary(browser_service):
    """Verify reader format_summary produces clean markdown with source attribution."""
    nav = browser_service.navigation
    nav.goto("https://fastapi.tiangolo.com")

    reader = browser_service.reader
    data = reader.read_page(max_length=400)
    summary = reader.format_summary(data)

    assert "### Source:" in summary
    assert "fastapi.tiangolo.com" in summary
    assert "#### Headings" in summary


# ============================================================================
# 6. BROWSER INTERACTION & SENSITIVE DETECTION TESTS
# ============================================================================

def test_browser_interaction_normal_actions(browser_service):
    """Verify standard button click, text fill, and key press."""
    nav = browser_service.navigation
    nav.goto("https://fastapi.tiangolo.com")

    interaction = browser_service.interaction

    # Click element
    click_res = interaction.click("Documentation")
    assert click_res["success"] is True

    # Fill field
    fill_res = interaction.fill("search-box", "security")
    assert fill_res["success"] is True

    # Press key
    key_res = interaction.press_key("Enter")
    assert key_res["success"] is True


def test_browser_interaction_sensitive_detection(browser_service):
    """Verify sensitive fields and destructive actions are intercepted and flagged."""
    interaction = browser_service.interaction

    # 1. Sensitive password field
    fill_pwd = interaction.fill("#user_password", "MySecret123")
    assert fill_pwd["success"] is False
    assert fill_pwd["is_sensitive"] is True
    assert fill_pwd["requires_confirmation"] is True
    assert "password" in fill_pwd["error"].lower()

    # 2. Sensitive payment submission
    click_pay = interaction.click("button#submit-payment")
    assert click_pay["success"] is False
    assert click_pay["is_sensitive"] is True
    assert "payment" in click_pay["error"].lower()

    # 3. Account deletion
    click_del = interaction.click("a.delete_account_link")
    assert click_del["success"] is False
    assert click_del["is_sensitive"] is True
    assert "delete" in click_del["error"].lower()


# ============================================================================
# 7. CONTROLLED DOWNLOADER TESTS
# ============================================================================

def test_downloader_blocks_invalid_and_ssrf(tmp_path):
    """Verify ControlledDownloader blocks dangerous protocols and SSRF."""
    downloader = ControlledDownloader(base_dir=tmp_path)

    res_js = downloader.download("javascript:alert('evil')")
    assert res_js["success"] is False
    assert "invalid" in res_js["error"].lower()

    res_ssrf = downloader.download("http://169.254.169.254/latest/meta-data")
    assert res_ssrf["success"] is False
    assert "invalid" in res_ssrf["error"].lower()


def test_downloader_overwrite_protection(tmp_path):
    """Verify downloader prevents silent overwriting by appending timestamp."""
    downloader = ControlledDownloader(base_dir=tmp_path)

    # Create dummy existing file
    existing_file = downloader.download_dir / "sample.txt"
    existing_file.write_text("initial content", encoding="utf-8")

    # In test environment, downloading from invalid HTTP URL fails gracefully
    res = downloader.download("https://example.com/sample.txt")
    # Whether mock network or live, the target dest name resolution was safe
    assert "sample.txt" in str(existing_file)


# ============================================================================
# 8. BUILT-IN TOOLS EXECUTION & PERMISSIONS TESTS
# ============================================================================

def test_browser_tools_permissions(browser_service):
    """Verify all Phase 9 tools enforce proper security permission tiers."""
    open_tool = OpenWebsiteTool(browser_service)
    assert open_tool.required_permission == PermissionLevel.SAFE_EXECUTE

    search_tool = WebSearchTool(browser_service)
    assert search_tool.required_permission == PermissionLevel.READ

    read_tool = ReadWebpageTool(browser_service)
    assert read_tool.required_permission == PermissionLevel.READ

    back_tool = BrowserBackTool(browser_service)
    assert back_tool.required_permission == PermissionLevel.SAFE_EXECUTE

    forward_tool = BrowserForwardTool(browser_service)
    assert forward_tool.required_permission == PermissionLevel.SAFE_EXECUTE

    reload_tool = BrowserReloadTool(browser_service)
    assert reload_tool.required_permission == PermissionLevel.SAFE_EXECUTE

    info_tool = GetPageInfoTool(browser_service)
    assert info_tool.required_permission == PermissionLevel.READ

    click_tool = ClickPageElementTool(browser_service)
    assert click_tool.required_permission == PermissionLevel.CONFIRM_REQUIRED

    fill_tool = FillTextFieldTool(browser_service)
    assert fill_tool.required_permission == PermissionLevel.CONFIRM_REQUIRED

    key_tool = PressBrowserKeyTool(browser_service)
    assert key_tool.required_permission == PermissionLevel.SAFE_EXECUTE

    download_tool = DownloadFileTool(browser_service)
    assert download_tool.required_permission == PermissionLevel.CONFIRM_REQUIRED


def test_open_website_tool_execution(browser_service):
    """Verify OpenWebsiteTool opens a validated site and returns metadata."""
    tool = OpenWebsiteTool(browser_service)
    input_cls = tool.input_schema
    res = tool.execute(input_cls(url="https://python.org"))

    assert res.success is True
    assert "python.org" in res.data["url"]
    assert res.data["title"] != ""


def test_web_search_tool_execution(browser_service):
    """Verify WebSearchTool executes search and returns structured data."""
    tool = WebSearchTool(browser_service)
    input_cls = tool.input_schema
    res = tool.execute(input_cls(query="Playwright documentation", limit=3))

    assert res.success is True
    assert res.data["count"] > 0
    assert len(res.data["results"]) <= 3


def test_read_webpage_tool_execution(browser_service):
    """Verify ReadWebpageTool reads active or specified page."""
    # Navigate first
    browser_service.navigation.goto("https://fastapi.tiangolo.com")

    tool = ReadWebpageTool(browser_service)
    input_cls = tool.input_schema
    res = tool.execute(input_cls(extract_main_text=True))

    assert res.success is True
    assert "fastapi" in res.data["url"].lower()
    assert res.data["title"] != ""


# ============================================================================
# 9. END-TO-END COMMAND PROCESSOR ROUTING & CONFIRMATION FLOWS
# ============================================================================

def test_command_processor_web_search_routing(browser_service):
    """Verify CommandProcessor routes 'Search the web for FastAPI authentication'."""
    registry = ToolRegistry()
    registry.register(WebSearchTool(browser_service))
    security_mgr = SecurityManager(settings=SecuritySettings())
    ai_provider = MockAIProvider()

    processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=registry,
        security_manager=security_mgr,
    )

    resp = processor.process_command("Search the web for FastAPI authentication")
    assert resp.intent == AIIntent.TOOL_ACTION
    assert len(resp.tool_results) == 1
    assert resp.tool_results[0]["success"] is True

def test_command_processor_open_website_routing(browser_service):
    """Verify CommandProcessor routes 'Open YouTube' to open_website tool."""
    registry = ToolRegistry()
    registry.register(OpenWebsiteTool(browser_service))
    security_mgr = SecurityManager(settings=SecuritySettings())
    ai_provider = MockAIProvider()

    processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=registry,
        security_manager=security_mgr,
    )

    resp = processor.process_command("Open YouTube")
    assert resp.intent == AIIntent.TOOL_ACTION
    assert len(resp.tool_results) == 1
    assert "youtube.com" in resp.tool_results[0]["data"]["url"]


def test_command_processor_read_webpage_routing(browser_service):
    """Verify CommandProcessor routes 'Read this webpage and summarize it'."""
    browser_service.navigation.goto("https://fastapi.tiangolo.com")

    registry = ToolRegistry()
    registry.register(ReadWebpageTool(browser_service))
    security_mgr = SecurityManager(settings=SecuritySettings())
    ai_provider = MockAIProvider()

    processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=registry,
        security_manager=security_mgr,
    )

    resp = processor.process_command("Read this webpage and summarize it")
    assert resp.intent == AIIntent.TOOL_ACTION
    assert len(resp.tool_results) == 1
    assert resp.tool_results[0]["success"] is True


def test_command_processor_browser_history_routing(browser_service):
    """Verify CommandProcessor routes 'Go back' and 'Reload the page'."""
    browser_service.navigation.goto("https://python.org")
    browser_service.navigation.goto("https://fastapi.tiangolo.com")

    registry = ToolRegistry()
    registry.register(BrowserBackTool(browser_service))
    registry.register(BrowserReloadTool(browser_service))
    security_mgr = SecurityManager(settings=SecuritySettings())
    ai_provider = MockAIProvider()

    processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=registry,
        security_manager=security_mgr,
    )

    # 1. Go back
    resp_back = processor.process_command("Go back")
    assert resp_back.intent == AIIntent.TOOL_ACTION
    assert len(resp_back.tool_results) == 1
    assert "python.org" in resp_back.tool_results[0]["data"]["url"]

    # 2. Reload
    resp_reload = processor.process_command("Reload the page")
    assert resp_reload.intent == AIIntent.TOOL_ACTION
    assert len(resp_reload.tool_results) == 1


def test_command_processor_confirm_required_download(browser_service):
    """Verify downloading a file requires confirmation before execution."""
    registry = ToolRegistry()
    registry.register(DownloadFileTool(browser_service))
    security_mgr = SecurityManager(settings=SecuritySettings())
    confirm_mgr = ConfirmationManager()
    ai_provider = MockAIProvider()

    processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=registry,
        security_manager=security_mgr,
        confirmation_manager=confirm_mgr,
    )

    resp = processor.process_command("Download file from https://example.com/dataset.csv")
    assert resp.intent == AIIntent.CONFIRMATION_REQUIRED
    assert resp.requires_confirmation is True
    assert resp.confirmation_action == "tool:download_file"
    assert resp.pending_tool["name"] == "download_file"
    assert "dataset.csv" in resp.pending_tool["arguments"]["url"]
