"""Comprehensive test suite for Phase 13: Vision & Screen Understanding.

Covers all 20 required verification scenarios:
1. Vision Provider Interface & Mock
2. Image Input Validation & Format Checks
3. Image Size & Dimension Limits
4. OCR Provider Interface & Text Extraction
5. Screen Analysis Workflow
6. UI Element Parsing & Classification
7. Confidence & Uncertainty Handling
8. Error Screenshot Analysis & Diagnostic Workflow
9. Phase 12 Developer Agent Integration
10. Browser Vision Integration & Privacy
11. Clipboard Image Analysis
12. Image File Analysis & Path Security
13. Privacy Rules & Zero Permanent Storage
14. Secret Redaction in Vision Text & OCR
15. Temporary File Cleanup & Retention
16. Camera Security & Disabled-by-Default Guard
17. No Autonomous Clicking Security Boundary
18. Tool Registry Integration & Permission Enforcement
19. Command Processor & Natural Language Routing
20. Provider Failure & Timeout Resilience
"""

from pathlib import Path
import pytest
from PIL import Image, ImageDraw

from app.ai.command_processor import CommandProcessor
from app.ai.context import ConversationContextManager
from app.ai.models import AIIntent
from app.ai.providers.mock import MockAIProvider
from app.config.settings import DatabaseSettings, SecuritySettings, Settings, VisionSettings
from app.database.connection import DatabaseManager
from app.database.repositories.audit import AuditRepository
from app.database.repositories.workspaces import WorkspaceRepository
from app.database.schema import initialize_database_schema
from app.developer.code_reader import CodeReader
from app.developer.workspace import WorkspaceManager
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.builtin.vision_tools import (
    AnalyzeClipboardImageTool,
    AnalyzeErrorScreenshotTool,
    AnalyzeImageTool,
    AnalyzeScreenTool,
    CaptureCameraFrameTool,
    DetectScreenElementsTool,
    ReadImageTextTool,
)
from app.tools.registry import ToolRegistry
from app.vision.browser_vision import BrowserVisionService
from app.vision.camera import CameraDisabledError, CameraService
from app.vision.error_analyzer import VisualErrorAnalyzer
from app.vision.input_handler import ImageInputHandler, ImageValidationError
from app.vision.models import (
    ConfidenceLevel,
    ImageSourceType,
    TextBlock,
    UIElement,
    UIElementType,
    VisionResult,
)
from app.vision.ocr.base import BaseOCRProvider
from app.vision.ocr.mock import MockOCRProvider
from app.vision.privacy import VisionPrivacyProtector
from app.vision.providers.base import BaseVisionProvider
from app.vision.providers.mock import MockVisionProvider
from app.vision.screen_analyzer import ScreenAnalyzer


# =============================================================================
# Fixtures
# =============================================================================
@pytest.fixture
def temp_vision_env(tmp_path):
    """Assembles all Phase 13 components in an isolated test environment."""
    # 1. Database & Security
    db_file = tmp_path / "test_vision.db"
    db_mgr = DatabaseManager(DatabaseSettings(url=f"sqlite:///{db_file}"))
    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)

    audit_repo = AuditRepository(db_mgr)
    workspace_repo = WorkspaceRepository(db_mgr)
    sec_manager = SecurityManager(SecuritySettings(default_permission="SAFE_EXECUTE"), audit_repo=audit_repo)

    # 2. Vision Settings & Directories
    temp_dir = tmp_path / "temp_vision"
    temp_dir.mkdir(parents=True, exist_ok=True)
    vision_settings = VisionSettings(
        provider="mock",
        ocr_provider="mock",
        temp_dir=str(temp_dir),
        max_image_size_mb=5.0,
        max_dimension=1920,
        camera_enabled=False,
        redact_secrets=True,
    )

    # 3. Vision Core Subsystems
    privacy_protector = VisionPrivacyProtector(enabled=True)
    input_handler = ImageInputHandler(vision_settings)
    vision_provider = MockVisionProvider()
    ocr_provider = MockOCRProvider()

    screen_analyzer = ScreenAnalyzer(
        vision_provider=vision_provider,
        ocr_provider=ocr_provider,
        input_handler=input_handler,
        privacy_protector=privacy_protector,
        settings=vision_settings,
    )

    # 4. Phase 12 Developer Workspace Setup
    dev_root = tmp_path / "sample_project"
    dev_root.mkdir()
    (dev_root / "app").mkdir()
    sample_file = dev_root / "app" / "server.py"
    sample_file.write_text(
        "def start_server():\n"
        "    port = 8080\n"
        "    if not port:\n"
        "        raise ConnectionError('Port unassigned')\n"
        "    return True\n",
        encoding="utf-8",
    )

    ws_mgr = WorkspaceManager(workspace_repo)
    ws_mgr.open_workspace(dev_root)
    code_reader = CodeReader(ws_mgr)

    visual_error_analyzer = VisualErrorAnalyzer(
        screen_analyzer=screen_analyzer,
        vision_provider=vision_provider,
        workspace_manager=ws_mgr,
        code_reader=code_reader,
        privacy_protector=privacy_protector,
    )

    browser_vision = BrowserVisionService(
        screen_analyzer=screen_analyzer,
        privacy_protector=privacy_protector,
    )

    camera_service = CameraService(
        vision_provider=vision_provider,
        input_handler=input_handler,
        settings=vision_settings,
    )

    # 5. Tool Registry
    tool_registry = ToolRegistry()
    t_screen = AnalyzeScreenTool(screen_analyzer)
    t_image = AnalyzeImageTool(screen_analyzer)
    t_ocr = ReadImageTextTool(screen_analyzer)
    t_elem = DetectScreenElementsTool(screen_analyzer)
    t_err = AnalyzeErrorScreenshotTool(visual_error_analyzer)
    t_clip = AnalyzeClipboardImageTool(screen_analyzer)
    t_cam = CaptureCameraFrameTool(camera_service)

    tool_registry.register(t_screen)
    tool_registry.register(t_image)
    tool_registry.register(t_ocr)
    tool_registry.register(t_elem)
    tool_registry.register(t_err)
    tool_registry.register(t_clip)
    tool_registry.register(t_cam)

    # 6. AI & Command Processor
    ai_provider = MockAIProvider()
    command_processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=tool_registry,
        security_manager=sec_manager,
    )

    # 7. Helper: Create test image
    test_img = Image.new("RGB", (640, 480), color=(30, 40, 60))
    d = ImageDraw.Draw(test_img)
    d.text((20, 20), "JARVIS Vision Test Image", fill=(255, 255, 255))
    test_img_path = tmp_path / "fixture.png"
    test_img.save(test_img_path, format="PNG")

    return {
        "db": db_mgr,
        "sec_manager": sec_manager,
        "vision_settings": vision_settings,
        "privacy_protector": privacy_protector,
        "input_handler": input_handler,
        "vision_provider": vision_provider,
        "ocr_provider": ocr_provider,
        "screen_analyzer": screen_analyzer,
        "visual_error_analyzer": visual_error_analyzer,
        "browser_vision": browser_vision,
        "camera_service": camera_service,
        "tool_registry": tool_registry,
        "ai_provider": ai_provider,
        "command_processor": command_processor,
        "fixture_image": test_img_path,
        "tmp_path": tmp_path,
        "dev_root": dev_root,
    }


# =============================================================================
# SCENARIO 1: Vision Provider Interface & Mock
# =============================================================================
def test_scenario_01_vision_provider_interface_and_mock(temp_vision_env):
    provider: MockVisionProvider = temp_vision_env["vision_provider"]
    fixture: Path = temp_vision_env["fixture_image"]

    assert provider.name == "mock"
    assert provider.is_available() is True

    # Test describe_image
    res = provider.describe_image(fixture)
    assert res.success is True
    assert "Mock Vision" in res.description
    assert res.confidence > 0.8

    # Test queueing canned response
    canned = VisionResult(
        success=True,
        description="Custom Queued Vision Result",
        confidence=0.99,
        provider="mock",
    )
    provider.queue_result(canned)

    res2 = provider.analyze_image(fixture)
    assert res2.description == "Custom Queued Vision Result"
    assert res2.confidence == 0.99


# =============================================================================
# SCENARIO 2: Image Input Validation & Format Checks
# =============================================================================
def test_scenario_02_image_input_validation_formats(temp_vision_env):
    handler: ImageInputHandler = temp_vision_env["input_handler"]
    tmp_path: Path = temp_vision_env["tmp_path"]

    # 1. Supported formats: PNG, JPG, BMP, WEBP
    for ext, fmt in [(".png", "PNG"), (".jpg", "JPEG"), (".bmp", "BMP")]:
        p = tmp_path / f"test_format{ext}"
        im = Image.new("RGB", (100, 100), color=(100, 100, 100))
        im.save(p, format=fmt)

        resolved, loaded = handler.validate_and_load_file(p)
        assert resolved == p.resolve()
        assert loaded.size == (100, 100)

    # 2. Unsupported format (.txt / .exe)
    invalid_file = tmp_path / "bad.txt"
    invalid_file.write_text("not an image", encoding="utf-8")
    with pytest.raises(ImageValidationError) as exc:
        handler.validate_and_load_file(invalid_file)
    assert "Unsupported image extension" in str(exc.value)

    # 3. Non-existent file
    with pytest.raises(ImageValidationError) as exc2:
        handler.validate_and_load_file(tmp_path / "non_existent.png")
    assert "does not exist" in str(exc2.value)


# =============================================================================
# SCENARIO 3: Image Size & Dimension Limits
# =============================================================================
def test_scenario_03_image_size_and_dimension_limits(temp_vision_env):
    handler: ImageInputHandler = temp_vision_env["input_handler"]
    tmp_path: Path = temp_vision_env["tmp_path"]

    # 1. Over max size limit (5MB set in fixture)
    huge_file = tmp_path / "huge.png"
    # Create fake oversized file with padding
    with open(huge_file, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + (b"\x00" * int(6 * 1024 * 1024)))

    with pytest.raises(ImageValidationError) as exc:
        handler.validate_and_load_file(huge_file)
    assert "exceeds maximum allowed limit" in str(exc.value)

    # 2. Oversized dimensions: auto-scaled within max_dimension (1920)
    large_dim_file = tmp_path / "large_dim.png"
    im = Image.new("RGB", (2500, 1500), color=(50, 50, 50))
    im.save(large_dim_file, format="PNG")

    _, loaded = handler.validate_and_load_file(large_dim_file)
    assert loaded.size[0] <= 1920
    assert loaded.size[1] <= 1920


# =============================================================================
# SCENARIO 4: OCR Provider Interface & Text Extraction
# =============================================================================
def test_scenario_04_ocr_provider_interface_and_mock(temp_vision_env):
    ocr: MockOCRProvider = temp_vision_env["ocr_provider"]
    fixture: Path = temp_vision_env["fixture_image"]

    assert ocr.name == "mock"
    assert ocr.is_available() is True

    # Default extraction
    text = ocr.extract_text(fixture)
    assert "System Ready" in text

    # Structured blocks
    blocks = ocr.extract_text_blocks(fixture)
    assert len(blocks) >= 1
    assert blocks[0].bounding_box is not None
    assert blocks[0].confidence > 0.8

    # Canned queue
    ocr.queue_text("Queued OCR Line 1\nQueued OCR Line 2")
    q_text = ocr.extract_text(fixture)
    assert "Queued OCR Line 1" in q_text


# =============================================================================
# SCENARIO 5: Screen Analysis Workflow
# =============================================================================
def test_scenario_05_screen_analysis_workflow(temp_vision_env):
    analyzer: ScreenAnalyzer = temp_vision_env["screen_analyzer"]
    fixture: Path = temp_vision_env["fixture_image"]

    result = analyzer.analyze_screen(screenshot_path=fixture, context="Inspecting editor")

    assert result.success is True
    assert result.source_type == ImageSourceType.SCREENSHOT
    assert len(result.detected_elements) >= 1
    assert any(e.type == UIElementType.WINDOW for e in result.detected_elements)
    assert result.confidence_level in (ConfidenceLevel.CLEARLY_VISIBLE, ConfidenceLevel.LIKELY)


# =============================================================================
# SCENARIO 6: UI Element Parsing & Classification
# =============================================================================
def test_scenario_06_ui_element_parsing_and_types(temp_vision_env):
    analyzer: ScreenAnalyzer = temp_vision_env["screen_analyzer"]
    fixture: Path = temp_vision_env["fixture_image"]

    result = analyzer.detect_screen_elements(screenshot_path=fixture)
    assert result.success is True

    elements = result.detected_elements
    assert len(elements) >= 3

    types_present = {e.type for e in elements}
    assert UIElementType.BUTTON in types_present
    assert UIElementType.INPUT in types_present

    # Inspect bounds and hints
    login_btn = next((e for e in elements if e.id == "btn_login"), None)
    assert login_btn is not None
    assert login_btn.bounding_box == [500, 400, 620, 440]
    assert login_btn.enabled is True
    assert login_btn.location_hint == "center"


# =============================================================================
# SCENARIO 7: Confidence & Uncertainty Handling
# =============================================================================
def test_scenario_07_confidence_and_uncertainty_handling(temp_vision_env):
    # Verify accurate categorization across confidence bands
    r_high = VisionResult(success=True, description="Clear view", confidence=0.92)
    assert r_high.confidence_level == ConfidenceLevel.CLEARLY_VISIBLE
    assert "[High Confidence]" in r_high.format_summary()

    r_likely = VisionResult(success=True, description="Likely button", confidence=0.72)
    assert r_likely.confidence_level == ConfidenceLevel.LIKELY
    assert "[Likely]" in r_likely.format_summary()

    r_uncertain = VisionResult(success=True, description="Obscured label", confidence=0.45)
    assert r_uncertain.confidence_level == ConfidenceLevel.UNCERTAIN
    assert "[Uncertain / Partially Obscured]" in r_uncertain.format_summary()

    r_low = VisionResult(success=True, description="Unclear noise", confidence=0.15)
    assert r_low.confidence_level == ConfidenceLevel.NOT_DETECTED
    assert "[Low Confidence / Not Clearly Detected]" in r_low.format_summary()


# =============================================================================
# SCENARIO 8: Error Screenshot Analysis Workflow
# =============================================================================
def test_scenario_08_error_screenshot_analysis_workflow(temp_vision_env):
    err_analyzer: VisualErrorAnalyzer = temp_vision_env["visual_error_analyzer"]
    fixture: Path = temp_vision_env["fixture_image"]

    result = err_analyzer.analyze_error_screenshot(screenshot_path=fixture)

    assert result.success is True
    assert len(result.errors) >= 1
    assert "OperationalError: database is locked" in result.errors[0]
    assert result.metadata.get("error_type") == "OperationalError"

    # Verify safe next steps recommendation
    assert any("not executed automatically" in obs for obs in result.observations)


# =============================================================================
# SCENARIO 9: Phase 12 Developer Agent Integration
# =============================================================================
def test_scenario_09_developer_agent_integration(temp_vision_env):
    err_analyzer: VisualErrorAnalyzer = temp_vision_env["visual_error_analyzer"]
    provider: MockVisionProvider = temp_vision_env["vision_provider"]
    fixture: Path = temp_vision_env["fixture_image"]

    # Queue error mentioning file inside active developer workspace: app/server.py:4
    provider.queue_result(
        VisionResult(
            success=True,
            description="Detected server failure",
            extracted_text=[
                "Traceback (most recent call last):",
                "  File \"app/server.py\", line 4, in start_server",
                "    raise ConnectionError(\"Port unassigned\")",
                "ConnectionError: Port unassigned",
            ],
            confidence=0.96,
            provider="mock",
        )
    )

    result = err_analyzer.analyze_error_screenshot(screenshot_path=fixture)
    assert result.success is True
    assert result.metadata.get("fault_line") == 4
    assert result.metadata.get("workspace_correlated") is True

    # Verify source snippet from Phase 12 code reader was attached
    obs_text = " ".join(result.observations)
    assert "Correlated Workspace File" in obs_text
    assert "ConnectionError" in obs_text


# =============================================================================
# SCENARIO 10: Browser Vision Integration & Privacy
# =============================================================================
def test_scenario_10_browser_vision_integration(temp_vision_env):
    browser_v: BrowserVisionService = temp_vision_env["browser_vision"]
    fixture: Path = temp_vision_env["fixture_image"]

    result = browser_v.analyze_webpage_view(image_path=fixture, context="Checking dashboard")

    assert result.success is True
    assert result.source_type == ImageSourceType.BROWSER
    assert result.image_path is not None


# =============================================================================
# SCENARIO 11: Clipboard Image Analysis
# =============================================================================
def test_scenario_11_clipboard_image_analysis(temp_vision_env):
    analyzer: ScreenAnalyzer = temp_vision_env["screen_analyzer"]

    # Inject mock clipboard image
    clip_img = Image.new("RGB", (300, 200), color=(10, 80, 40))
    ImageInputHandler.set_test_clipboard_image(clip_img)

    clip_path = analyzer.input_handler.grab_clipboard_image()
    assert clip_path is not None
    assert clip_path.exists()

    # Analyze grabbed clipboard image
    res = analyzer.analyze_local_image(clip_path)
    assert res.success is True
    assert res.confidence > 0.8

    # Cleanup test state
    analyzer.input_handler.cleanup_temp_file(clip_path)
    ImageInputHandler.set_test_clipboard_image(None)


# =============================================================================
# SCENARIO 12: Image File Analysis with Path Security
# =============================================================================
def test_scenario_12_image_file_analysis_with_path_security(temp_vision_env):
    tool: AnalyzeImageTool = temp_vision_env["tool_registry"].get("analyze_image")
    fixture: Path = temp_vision_env["fixture_image"]
    tmp_path: Path = temp_vision_env["tmp_path"]

    # Valid file execution
    res = tool.execute({"image_path": str(fixture), "prompt": "Describe this test image"})
    assert res.success is True
    assert "Mock Vision" in res.message

    # Non-existent path fails safely
    res_bad = tool.execute({"image_path": str(tmp_path / "does_not_exist.png")})
    assert res_bad.success is False
    assert "does not exist" in res_bad.error


# =============================================================================
# SCENARIO 13: Privacy Rules & Zero Permanent Storage
# =============================================================================
def test_scenario_13_privacy_rules_and_no_permanent_screenshot_storage(temp_vision_env):
    analyzer: ScreenAnalyzer = temp_vision_env["screen_analyzer"]

    # Analyze screen with automatic cleanup
    temp_screen = analyzer.capture_screenshot()
    assert temp_screen.exists()

    result = analyzer.analyze_screen(screenshot_path=temp_screen, cleanup_after=True)
    assert result.success is True
    # Confirm temp image file was safely removed
    assert not temp_screen.exists()


# =============================================================================
# SCENARIO 14: Secret Redaction in Vision Text & OCR
# =============================================================================
def test_scenario_14_secret_redaction_in_vision_text(temp_vision_env):
    privacy: VisionPrivacyProtector = temp_vision_env["privacy_protector"]

    # 1. Direct text redaction
    raw_str = (
        "Server config: API_KEY='sk-123456789012345678901234' and "
        "TOKEN='ghp_123456789012345678901234567890123456' with password: 'my_secret_pwd_123'"
    )
    cleaned = privacy.redact_text(raw_str)
    assert "sk-1234" not in cleaned
    assert "[REDACTED_API_KEY]" in cleaned
    assert "ghp_1234" not in cleaned
    assert "[REDACTED_GITHUB_TOKEN]" in cleaned
    assert "my_secret_pwd_123" not in cleaned
    assert "[REDACTED_PASSWORD]" in cleaned

    # 2. VisionResult structure redaction
    result = VisionResult(
        success=True,
        description="Found key sk-abcdef123456789012345678",
        extracted_text=["Access key: AKIA1234567890ABCDEF"],
        errors=["Invalid token: sk-999999999999999999999999"],
        confidence=0.9,
    )
    redacted = privacy.redact_vision_result(result)
    assert "sk-abcdef" not in redacted.description
    assert "[REDACTED_API_KEY]" in redacted.description
    assert "AKIA" not in redacted.extracted_text[0]
    assert "[REDACTED_AWS_KEY]" in redacted.extracted_text[0]
    assert "sk-9999" not in redacted.errors[0]


# =============================================================================
# SCENARIO 15: Temporary File Cleanup & Retention
# =============================================================================
def test_scenario_15_temporary_file_cleanup(temp_vision_env):
    handler: ImageInputHandler = temp_vision_env["input_handler"]
    temp_dir = Path(temp_vision_env["vision_settings"].temp_dir)

    # Create dummy temp image
    im = Image.new("RGB", (50, 50), color=(10, 10, 10))
    p1 = handler.save_temp_image(im, prefix="vision_temp")
    assert p1.exists()

    # Manual cleanup
    ok = handler.cleanup_temp_file(p1)
    assert ok is True
    assert not p1.exists()

    # Expired cleanup batch test
    p2 = handler.save_temp_image(im, prefix="vision_temp")
    # Clean with max_age_seconds=0 (immediately expired)
    cleaned_count = handler.cleanup_expired_temp_files(max_age_seconds=0)
    assert cleaned_count >= 1
    assert not p2.exists()


# =============================================================================
# SCENARIO 16: Camera Security & Disabled-by-Default Guard
# =============================================================================
def test_scenario_16_camera_security_and_disabled_by_default(temp_vision_env):
    cam: CameraService = temp_vision_env["camera_service"]

    # Camera must be disabled by default
    assert cam.is_enabled is False

    # Attempting frame capture raises CameraDisabledError
    with pytest.raises(CameraDisabledError) as exc:
        cam.capture_frame()
    assert "Camera capture is disabled by security policy" in str(exc.value)

    # Enabling explicitly allows authorized capture
    cam.settings.camera_enabled = True
    assert cam.is_enabled is True

    frame_result = cam.capture_frame(prompt="Test camera capture")
    assert frame_result.success is True
    assert frame_result.source_type == ImageSourceType.CAMERA
    assert cam.is_capturing is False  # Capturing flag resets immediately

    # Revert back to disabled
    cam.settings.camera_enabled = False


# =============================================================================
# SCENARIO 17: No Autonomous Clicking Security Boundary
# =============================================================================
def test_scenario_17_no_autonomous_clicking_security_boundary(temp_vision_env):
    registry: ToolRegistry = temp_vision_env["tool_registry"]
    elem_tool: DetectScreenElementsTool = registry.get("detect_screen_elements")

    # Verify tool description explicitly confirms descriptive-only behavior
    assert "does NOT authorize or perform autonomous clicks" in elem_tool.description
    assert elem_tool.required_permission == PermissionLevel.READ

    # Execution returns descriptive text without clicking any system coordinates
    res = elem_tool.execute({})
    assert res.success is True
    assert "UI elements:" in res.message
    assert "btn_login" in res.message


# =============================================================================
# SCENARIO 18: Tool Registry Integration & Permission Enforcement
# =============================================================================
def test_scenario_18_tool_registry_and_permissions(temp_vision_env):
    registry: ToolRegistry = temp_vision_env["tool_registry"]

    # Check all 7 vision tools
    expected_tools = {
        "analyze_screen": PermissionLevel.SAFE_EXECUTE,
        "analyze_image": PermissionLevel.READ,
        "read_image_text": PermissionLevel.READ,
        "detect_screen_elements": PermissionLevel.READ,
        "analyze_error_screenshot": PermissionLevel.SAFE_EXECUTE,
        "analyze_clipboard_image": PermissionLevel.SAFE_EXECUTE,
        "capture_camera_frame": PermissionLevel.SENSITIVE,
    }

    for name, expected_perm in expected_tools.items():
        tool = registry.get(name)
        assert tool is not None, f"Tool {name} should be registered"
        assert tool.required_permission == expected_perm, f"Tool {name} permission mismatch"


# =============================================================================
# SCENARIO 19: Command Processor & Natural Language Routing
# =============================================================================
def test_scenario_19_command_processor_routing(temp_vision_env):
    cp: CommandProcessor = temp_vision_env["command_processor"]

    # 1. Screen analysis trigger
    resp1 = cp.process_command("Analyze my screen")
    assert any(tc.name == "analyze_screen" for tc in resp1.tool_calls)
    assert resp1.intent == AIIntent.TOOL_ACTION
    assert resp1.tool_results[0]["success"] is True

    # 2. Error analysis trigger
    resp2 = cp.process_command("Explain this error message")
    assert any(tc.name == "analyze_error_screenshot" for tc in resp2.tool_calls)
    assert resp2.intent == AIIntent.TOOL_ACTION
    assert resp2.tool_results[0]["success"] is True

    # 3. OCR text trigger
    resp3 = cp.process_command("Read the text on my screen")
    assert any(tc.name == "read_image_text" for tc in resp3.tool_calls)
    assert resp3.intent == AIIntent.TOOL_ACTION
    assert resp3.tool_results[0]["success"] is True

    # 4. Element detection trigger
    resp4 = cp.process_command("What button should I click?")
    assert any(tc.name == "detect_screen_elements" for tc in resp4.tool_calls)
    assert resp4.intent == AIIntent.TOOL_ACTION
    assert resp4.tool_results[0]["success"] is True


# =============================================================================
# SCENARIO 20: Provider Failure & Timeout Resilience
# =============================================================================
def test_scenario_20_provider_failure_and_timeout_resilience(temp_vision_env):
    provider: MockVisionProvider = temp_vision_env["vision_provider"]
    analyzer: ScreenAnalyzer = temp_vision_env["screen_analyzer"]
    fixture: Path = temp_vision_env["fixture_image"]

    # 1. Timeout resilience
    provider.set_simulate_timeout(True)
    with pytest.raises(TimeoutError) as exc:
        analyzer.analyze_screen(screenshot_path=fixture)
    assert "timed out" in str(exc.value)

    # 2. Injected provider exception
    provider.set_error(RuntimeError("Vision model engine crashed"))
    with pytest.raises(RuntimeError) as exc2:
        analyzer.analyze_screen(screenshot_path=fixture)
    assert "engine crashed" in str(exc2.value)
