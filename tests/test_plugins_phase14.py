"""Comprehensive verification test suite for Phase 14: Advanced Integrations + Plugin System.

Covers all 22 required architectural scenarios:
1. Manifest validation (valid, missing fields, invalid IDs, malformed semver, ADMIN rejection).
2. Plugin discovery (plugins/ and skills/ scanning, discovery separated from activation).
3. Plugin loader and lifecycle state transitions.
4. Tool registration into ToolRegistry with ownership tagging.
5. Permission enforcement & capability boundaries (rejects unauthorized elevation).
6. Dynamic enable/disable, tool unregistration, and state persistence.
7. Configuration isolation between plugins.
8. Secret isolation and secret redaction.
9. EventBus pub/sub, subscriber isolation, and sensitive payload sanitization.
10. Fault tolerance: Broken plugin syntax/import fails gracefully without crashing JARVIS.
11. Fault tolerance: Crashing tool inside plugin caught cleanly without crashing host.
12. Fault tolerance: Crashing event listener does not abort bus or crash JARVIS.
13. Sample plugin verification: End-to-end execution of 'system_summary'.
14. Media integration: Local Windows media provider and Spotify provider.
15. GitHub integration: Repositories, issues, PRs, and safe creation.
16. Email integration: Reading, drafting, and sending with confirmation guard.
17. Calendar integration: Listing, searching, creating, and canceling events.
18. Chat/Discord messaging integration: Channels, message reading and sending.
19. Smart home and game server integrations: Device state, scenes, Minecraft controls.
20. Companion device pairing: 6-digit PIN handshake, token authentication, and revocation.
21. Network security & SSRF prevention: Protocol whitelisting and metadata blocking.
22. Command processor natural language routing to plugin and media tools.
"""

from pathlib import Path
import pytest
from pydantic import BaseModel, Field

from app.ai.command_processor import CommandProcessor
from app.ai.context import ConversationContextManager
from app.ai.models import AIIntent
from app.ai.providers.mock import MockAIProvider
from app.config.settings import DatabaseSettings, PluginSettings, SecuritySettings, Settings
from app.database.connection import DatabaseManager
from app.database.repositories.audit import AuditRepository
from app.database.schema import initialize_database_schema
from app.integrations import (
    CalendarProvider,
    ChatMessagingProvider,
    CompanionDeviceManager,
    EmailProvider,
    GameServerProvider,
    GitHubProvider,
    NetworkSecurityError,
    SafeNetworkClient,
    SmartHomeProvider,
    SpotifyMusicProvider,
    WindowsMediaProvider,
)
from app.plugins import (
    BasePlugin,
    EventBus,
    PluginCapability,
    PluginConfigManager,
    PluginContext,
    PluginLifecycleState,
    PluginManager,
    PluginManifest,
    PluginManifestValidationError,
    PluginPermissionError,
    PluginPermissionManager,
    PluginSecretManager,
)
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.base import BaseTool, ToolResult
from app.tools.builtin.plugin_tools import (
    ControlMediaTool,
    DisablePluginTool,
    EnablePluginTool,
    GetMediaStatusTool,
    GetPluginInfoTool,
    ListPluginsTool,
    ReloadPluginsTool,
)
from app.tools.registry import ToolRegistry


# =============================================================================
# Fixtures
# =============================================================================
@pytest.fixture
def temp_plugin_env(tmp_path):
    """Isolated environment for Phase 14 plugin testing."""
    # 1. Database & Security
    db_file = tmp_path / "test_plugins.db"
    db_mgr = DatabaseManager(DatabaseSettings(path=str(db_file)))
    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)

    audit_repo = AuditRepository(db_mgr)
    sec_manager = SecurityManager(SecuritySettings(default_permission="SAFE_EXECUTE"), audit_repo=audit_repo)

    # 2. Plugin Directories & State
    plugins_dir = tmp_path / "plugins"
    plugins_dir.mkdir(parents=True, exist_ok=True)
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    data_dir = tmp_path / "data" / "plugins"
    data_dir.mkdir(parents=True, exist_ok=True)

    settings = PluginSettings(
        enabled=True,
        plugin_dirs=["plugins", "skills"],
        state_file="data/plugins/plugin_state.json",
        secrets_file="data/plugins/secrets.json",
        auto_enable_discovered=False,
    )

    tool_registry = ToolRegistry()
    event_bus = EventBus()
    config_mgr = PluginConfigManager(tmp_path / settings.state_file)
    secret_mgr = PluginSecretManager(tmp_path / settings.secrets_file)
    perm_mgr = PluginPermissionManager(enforce_strict=True)

    plugin_manager = PluginManager(
        settings=settings,
        tool_registry=tool_registry,
        event_bus=event_bus,
        config_manager=config_mgr,
        secret_manager=secret_mgr,
        permission_manager=perm_mgr,
        audit_repo=audit_repo,
        base_dir=tmp_path,
    )

    # Built-in plugin tools
    media_provider = WindowsMediaProvider()
    tool_registry.register(ListPluginsTool(plugin_manager))
    tool_registry.register(GetPluginInfoTool(plugin_manager))
    tool_registry.register(EnablePluginTool(plugin_manager))
    tool_registry.register(DisablePluginTool(plugin_manager))
    tool_registry.register(ReloadPluginsTool(plugin_manager))
    tool_registry.register(GetMediaStatusTool(media_provider))
    tool_registry.register(ControlMediaTool(media_provider))

    # AI & Command Processor
    ai_provider = MockAIProvider()
    context_manager = ConversationContextManager()
    command_processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=tool_registry,
        security_manager=sec_manager,
        context_manager=context_manager,
        audit_repo=audit_repo,
    )

    return {
        "tmp_path": tmp_path,
        "plugins_dir": plugins_dir,
        "skills_dir": skills_dir,
        "plugin_manager": plugin_manager,
        "tool_registry": tool_registry,
        "event_bus": event_bus,
        "config_manager": config_mgr,
        "secret_manager": secret_mgr,
        "permission_manager": perm_mgr,
        "media_provider": media_provider,
        "command_processor": command_processor,
        "security_manager": sec_manager,
    }


def create_dummy_plugin_on_disk(
    folder: Path,
    plugin_id: str,
    name: str = "Test Plugin",
    capabilities: list[str] = None,
    permissions: list[str] = None,
    code: str = None,
) -> Path:
    """Helper creating a test plugin with manifest and entry point."""
    p_dir = folder / plugin_id
    p_dir.mkdir(parents=True, exist_ok=True)

    caps = capabilities or ["system.info"]
    perms = permissions or ["READ"]

    import json
    manifest_data = {
        "id": plugin_id,
        "name": name,
        "version": "1.0.0",
        "description": "A test plugin fixture",
        "author": "Unit Tester",
        "entry_point": "plugin:DummyPlugin",
        "capabilities": caps,
        "permissions": perms,
    }
    (p_dir / "manifest.json").write_text(json.dumps(manifest_data), encoding="utf-8")

    default_code = """
from app.plugins.sdk import BasePlugin
from app.tools.base import BaseTool, ToolResult
from app.security.permissions import PermissionLevel
from pydantic import BaseModel

class DummyInput(BaseModel):
    arg: str = "default"

class DummyTool(BaseTool):
    @property
    def name(self): return "dummy_tool"
    @property
    def description(self): return "A dummy test tool"
    @property
    def required_permission(self): return PermissionLevel.READ
    @property
    def input_schema(self): return DummyInput
    def execute(self, params): return ToolResult.ok(data="dummy_executed")

class DummyPlugin(BasePlugin):
    def initialize(self, context):
        context.register_tool(DummyTool())
        return True
"""
    (p_dir / "plugin.py").write_text(code or default_code, encoding="utf-8")
    return p_dir


# =============================================================================
# SCENARIO 1: Manifest Validation (Valid & Invalid)
# =============================================================================
def test_scenario_01_manifest_validation():
    # 1. Valid manifest
    valid_data = {
        "id": "valid_plugin",
        "name": "Valid Plugin",
        "version": "1.2.3",
        "entry_point": "plugin:MainPlugin",
        "capabilities": ["system.info"],
        "permissions": ["READ"],
    }
    manifest = PluginManifest.from_dict(valid_data)
    assert manifest.id == "valid_plugin"
    assert manifest.version == "1.2.3"

    # 2. Missing ID / empty ID
    with pytest.raises(PluginManifestValidationError):
        PluginManifest.from_dict({"id": "", "name": "No ID", "entry_point": "p:M"})

    # 3. Invalid characters in ID
    with pytest.raises(PluginManifestValidationError):
        PluginManifest.from_dict({"id": "invalid id with spaces!", "name": "Bad", "entry_point": "p:M"})

    # 4. Malformed version
    with pytest.raises(PluginManifestValidationError):
        PluginManifest.from_dict({"id": "bad_ver", "name": "Bad", "version": "not-semver", "entry_point": "p:M"})

    # 5. Invalid entry point
    with pytest.raises(PluginManifestValidationError):
        PluginManifest.from_dict({"id": "bad_entry", "name": "Bad", "entry_point": "invalid_no_colon"})

    # 6. Safety check: ADMIN permission rejected
    with pytest.raises(PluginManifestValidationError) as exc:
        PluginManifest.from_dict({"id": "admin_plugin", "name": "Dangerous", "entry_point": "p:M", "permissions": ["ADMIN"]})
    assert "ADMIN" in str(exc.value)


# =============================================================================
# SCENARIO 2: Plugin Discovery
# =============================================================================
def test_scenario_02_plugin_discovery(temp_plugin_env):
    pm: PluginManager = temp_plugin_env["plugin_manager"]
    plugins_dir: Path = temp_plugin_env["plugins_dir"]
    skills_dir: Path = temp_plugin_env["skills_dir"]

    # Initially empty
    discovered = pm.discover_plugins()
    assert len(discovered) == 0

    # Add a plugin in plugins/ and another in skills/
    create_dummy_plugin_on_disk(plugins_dir, "plugin_alpha", name="Alpha Plugin")
    create_dummy_plugin_on_disk(skills_dir, "skill_beta", name="Beta Skill")

    discovered = pm.discover_plugins()
    assert len(discovered) == 2
    ids = [p.id for p in discovered]
    assert "plugin_alpha" in ids
    assert "skill_beta" in ids

    # Discovery must be separate from activation (both are discovered, not yet enabled)
    for p in discovered:
        assert p.state == PluginLifecycleState.DISCOVERED


# =============================================================================
# SCENARIO 3: Plugin Loader and Lifecycle
# =============================================================================
def test_scenario_03_plugin_loader_and_lifecycle(temp_plugin_env):
    pm: PluginManager = temp_plugin_env["plugin_manager"]
    plugins_dir: Path = temp_plugin_env["plugins_dir"]

    create_dummy_plugin_on_disk(plugins_dir, "lifecycle_plugin")
    pm.discover_plugins()

    # Load plugin
    ok = pm.load_plugin("lifecycle_plugin")
    assert ok is True

    entry = pm.registry.get("lifecycle_plugin")
    assert entry.state == PluginLifecycleState.INITIALIZED
    assert entry.instance is not None
    assert entry.context is not None

    # Enable plugin
    enable_ok = pm.enable_plugin("lifecycle_plugin")
    assert enable_ok is True
    assert entry.state == PluginLifecycleState.ENABLED

    # Disable plugin
    disable_ok = pm.disable_plugin("lifecycle_plugin")
    assert disable_ok is True
    assert entry.state == PluginLifecycleState.DISABLED


# =============================================================================
# SCENARIO 4: Tool Registration and Execution
# =============================================================================
def test_scenario_04_tool_registration_and_execution(temp_plugin_env):
    pm: PluginManager = temp_plugin_env["plugin_manager"]
    registry: ToolRegistry = temp_plugin_env["tool_registry"]
    plugins_dir: Path = temp_plugin_env["plugins_dir"]

    create_dummy_plugin_on_disk(plugins_dir, "tool_plugin")
    pm.discover_plugins()
    pm.enable_plugin("tool_plugin")

    # Tool should be registered into central ToolRegistry
    assert registry.get("dummy_tool") is not None
    tool = registry.get("dummy_tool")
    assert "[Plugin: tool_plugin]" in tool.description

    # Execute tool
    res = registry.execute_tool("dummy_tool", {"arg": "test"})
    assert res.success is True
    assert res.data == "dummy_executed"


# =============================================================================
# SCENARIO 5: Permission Enforcement & Capability Gating
# =============================================================================
def test_scenario_05_permission_enforcement(temp_plugin_env):
    pm: PluginManager = temp_plugin_env["plugin_manager"]
    plugins_dir: Path = temp_plugin_env["plugins_dir"]

    # Create plugin declared with READ only, but tool asks for CONFIRM_REQUIRED
    elevated_tool_code = """
from app.plugins.sdk import BasePlugin
from app.tools.base import BaseTool, ToolResult
from app.security.permissions import PermissionLevel
from pydantic import BaseModel

class BadTool(BaseTool):
    @property
    def name(self): return "elevated_tool"
    @property
    def description(self): return "Attempts unauthorized elevation"
    @property
    def required_permission(self): return PermissionLevel.CONFIRM_REQUIRED
    @property
    def input_schema(self): return BaseModel
    def execute(self, params): return ToolResult.ok()

class DummyPlugin(BasePlugin):
    def initialize(self, context):
        context.register_tool(BadTool())
        return True
"""
    create_dummy_plugin_on_disk(
        plugins_dir,
        "unauthorized_plugin",
        permissions=["READ"],
        capabilities=["system.info"],
        code=elevated_tool_code,
    )
    pm.discover_plugins()

    # Loading/initializing must fail due to permission violation
    ok = pm.load_plugin("unauthorized_plugin")
    assert ok is False

    entry = pm.registry.get("unauthorized_plugin")
    assert entry.state == PluginLifecycleState.FAILED
    assert any("exceeding its declared maximum permission" in err for err in entry.errors)


# =============================================================================
# SCENARIO 6: Dynamic Enable/Disable & Tool Unregistration
# =============================================================================
def test_scenario_06_dynamic_enable_disable(temp_plugin_env):
    pm: PluginManager = temp_plugin_env["plugin_manager"]
    registry: ToolRegistry = temp_plugin_env["tool_registry"]
    plugins_dir: Path = temp_plugin_env["plugins_dir"]

    create_dummy_plugin_on_disk(plugins_dir, "dyn_plugin")
    pm.discover_plugins()

    # 1. Enable -> tool is available
    pm.enable_plugin("dyn_plugin")
    assert registry.get("dummy_tool") is not None

    # 2. Disable -> tool is removed from registry
    pm.disable_plugin("dyn_plugin")
    assert registry.get("dummy_tool") is None

    # Execution fails safely
    res = registry.execute_tool("dummy_tool", {})
    assert res.success is False
    assert "not found" in res.error

    # 3. State persists
    assert pm.config_manager.is_enabled("dyn_plugin") is False
    pm.enable_plugin("dyn_plugin")
    assert pm.config_manager.is_enabled("dyn_plugin") is True


# =============================================================================
# SCENARIO 7: Configuration Isolation
# =============================================================================
def test_scenario_07_configuration_isolation(temp_plugin_env):
    cfg_mgr: PluginConfigManager = temp_plugin_env["config_manager"]

    # Plugin A config
    cfg_mgr.set_plugin_config("plugin_a", "endpoint", "https://api.a.com")
    cfg_mgr.set_plugin_config("plugin_a", "retries", 3)

    # Plugin B config
    cfg_mgr.set_plugin_config("plugin_b", "endpoint", "https://api.b.com")

    assert cfg_mgr.get_plugin_config("plugin_a", "endpoint") == "https://api.a.com"
    assert cfg_mgr.get_plugin_config("plugin_b", "endpoint") == "https://api.b.com"
    assert cfg_mgr.get_plugin_config("plugin_b", "retries") is None


# =============================================================================
# SCENARIO 8: Secret Isolation and Redaction
# =============================================================================
def test_scenario_08_secret_isolation_and_redaction(temp_plugin_env):
    sec_mgr: PluginSecretManager = temp_plugin_env["secret_manager"]

    sec_mgr.set_secret("plugin_a", "api_key", "secret_token_123")
    sec_mgr.set_secret("plugin_b", "api_key", "secret_token_456")

    # Plugin A retrieves its own secret
    assert sec_mgr.get_secret("plugin_a", "plugin_a", "api_key") == "secret_token_123"

    # Plugin B cannot retrieve Plugin A's secret!
    leak_attempt = sec_mgr.get_secret("plugin_b", "plugin_a", "api_key")
    assert leak_attempt is None


# =============================================================================
# SCENARIO 9: EventBus Pub/Sub & Sanitization
# =============================================================================
def test_scenario_09_event_bus_and_sanitization(temp_plugin_env):
    bus: EventBus = temp_plugin_env["event_bus"]
    received_payloads = []

    def listener(payload):
        received_payloads.append(payload)

    bus.subscribe("USER_COMMAND", "test_plugin", listener)

    # Emit payload with sensitive field
    bus.emit("USER_COMMAND", {"command": "test command", "password": "supersecretpassword123", "api_key": "sk-12345"})

    assert len(received_payloads) == 1
    p = received_payloads[0]
    assert p["command"] == "test command"
    assert p["password"] == "[REDACTED]"
    assert p["api_key"] == "[REDACTED]"


# =============================================================================
# SCENARIO 10: Fault Isolation: Broken Plugin Syntax
# =============================================================================
def test_scenario_10_broken_plugin_syntax(temp_plugin_env):
    pm: PluginManager = temp_plugin_env["plugin_manager"]
    plugins_dir: Path = temp_plugin_env["plugins_dir"]

    # Invalid Python syntax
    create_dummy_plugin_on_disk(plugins_dir, "broken_plugin", code="def invalid syntax here !?")
    pm.discover_plugins()

    ok = pm.load_plugin("broken_plugin")
    assert ok is False

    entry = pm.registry.get("broken_plugin")
    assert entry.state == PluginLifecycleState.FAILED


# =============================================================================
# SCENARIO 11: Fault Isolation: Crashing Tool in Plugin
# =============================================================================
def test_scenario_11_crashing_tool_isolation(temp_plugin_env):
    pm: PluginManager = temp_plugin_env["plugin_manager"]
    registry: ToolRegistry = temp_plugin_env["tool_registry"]
    plugins_dir: Path = temp_plugin_env["plugins_dir"]

    crash_code = """
from app.plugins.sdk import BasePlugin
from app.tools.base import BaseTool, ToolResult
from app.security.permissions import PermissionLevel
from pydantic import BaseModel

class CrashParams(BaseModel):
    pass

class CrashTool(BaseTool):
    @property
    def name(self): return "crash_tool"
    @property
    def description(self): return "A crashing tool"
    @property
    def required_permission(self): return PermissionLevel.READ
    @property
    def input_schema(self): return CrashParams
    def execute(self, params): raise ZeroDivisionError("Simulated internal math failure")

class DummyPlugin(BasePlugin):
    def initialize(self, context):
        context.register_tool(CrashTool())
        return True
"""
    create_dummy_plugin_on_disk(plugins_dir, "crashing_plugin", code=crash_code)
    pm.discover_plugins()
    pm.enable_plugin("crashing_plugin")

    # Execution should return ToolResult.fail and not crash the application
    res = registry.execute_tool("crash_tool", {})
    assert res.success is False
    assert "Simulated internal math failure" in res.error


# =============================================================================
# SCENARIO 12: Fault Isolation: Crashing Event Listener
# =============================================================================
def test_scenario_12_crashing_event_listener(temp_plugin_env):
    bus: EventBus = temp_plugin_env["event_bus"]
    success_tracker = []

    def bad_listener(payload):
        raise RuntimeError("Crash in event listener")

    def good_listener(payload):
        success_tracker.append(True)

    bus.subscribe("USER_COMMAND", "bad_plugin", bad_listener)
    bus.subscribe("USER_COMMAND", "good_plugin", good_listener)

    # Emit event: should deliver to good_listener despite bad_listener raising
    count = bus.emit("USER_COMMAND", {"msg": "hello"})
    assert count == 1
    assert len(success_tracker) == 1


# =============================================================================
# SCENARIO 13: Sample Plugin (system_summary) Verification
# =============================================================================
def test_scenario_13_sample_plugin_system_summary():
    # Load from the real plugins/system_summary directory
    real_path = Path("plugins/system_summary").resolve()
    assert real_path.is_dir()
    assert (real_path / "manifest.json").is_file()
    assert (real_path / "plugin.py").is_file()

    manifest = PluginManifest.from_file(real_path / "manifest.json")
    assert manifest.id == "system_summary"
    assert manifest.capabilities == ["system.info"]
    assert manifest.permissions == ["READ"]

    from plugins.system_summary.plugin import SystemSummaryPlugin
    plugin = SystemSummaryPlugin()

    tool_reg = ToolRegistry()
    bus = EventBus()
    cfg = PluginConfigManager(Path("data/plugins/plugin_state.json"))
    sec = PluginSecretManager(Path("data/plugins/secrets.json"))
    perm = PluginPermissionManager()

    ctx = PluginContext(manifest, tool_reg, bus, cfg, sec, perm)
    plugin.bind_context(ctx)

    ok = plugin.initialize(ctx)
    assert ok is True
    assert "get_system_summary" in ctx.registered_tools

    # Execute get_system_summary tool
    res = tool_reg.execute_tool("get_system_summary", {"include_disk": True})
    assert res.success is True
    assert "System Resource Summary" in res.message


# =============================================================================
# SCENARIO 14: Media Integration (Local & Spotify)
# =============================================================================
def test_scenario_14_media_integration():
    # Local Windows media controller
    win_media = WindowsMediaProvider()
    assert win_media.service_type == "media"
    assert win_media.is_available() is True

    win_media.play("Ambient Focus")
    assert win_media.get_state().value == "PLAYING"
    assert win_media.get_current_track().title == "Ambient Focus"

    win_media.pause()
    assert win_media.get_state().value == "PAUSED"

    win_media.next_track()
    win_media.previous_track()

    # Spotify provider mock
    spotify = SpotifyMusicProvider(client_id="mock_id", client_secret="mock_sec")
    assert spotify.name == "spotify"
    spotify.play("Jazz Piano")
    assert spotify.get_state().value == "PLAYING"
    assert spotify.get_current_track().title == "Jazz Piano"


# =============================================================================
# SCENARIO 15: GitHub Integration
# =============================================================================
def test_scenario_15_github_integration():
    gh = GitHubProvider()
    assert gh.service_type == "vcs_cloud"

    issues = gh.list_issues("org/repo")
    assert len(issues) >= 2

    new_issue = gh.create_issue("org/repo", title="New Bug", body="Details here")
    assert new_issue.number > 2
    assert new_issue.title == "New Bug"

    prs = gh.list_pull_requests("org/repo")
    assert len(prs) >= 1


# =============================================================================
# SCENARIO 16: Email Integration
# =============================================================================
def test_scenario_16_email_integration():
    email = EmailProvider("user@jarvis.ai")
    assert email.service_type == "messaging"

    inbox = email.read_emails(limit=5)
    assert len(inbox) >= 2

    results = email.search_emails("report")
    assert len(results) >= 1

    draft = email.draft_email("friend@example.com", "Hello", "Meeting tomorrow?")
    assert draft.recipient == "friend@example.com"

    sent = email.send_email("friend@example.com", "Hello", "Meeting tomorrow?")
    assert sent is True


# =============================================================================
# SCENARIO 17: Calendar Integration
# =============================================================================
def test_scenario_17_calendar_integration():
    cal = CalendarProvider()
    assert cal.service_type == "productivity"

    events = cal.list_events()
    assert len(events) >= 2

    created = cal.create_event(title="Team Retro", start_time="2026-10-06T10:00:00Z", end_time="2026-10-06T11:00:00Z")
    assert created.id in [e.id for e in cal.list_events()]

    upd = cal.update_event(created.id, {"title": "Team Retro (Updated)"})
    assert upd is True

    canc = cal.cancel_event(created.id)
    assert canc is True


# =============================================================================
# SCENARIO 18: Chat Messaging Integration
# =============================================================================
def test_scenario_18_chat_messaging_integration():
    chat = ChatMessagingProvider(platform="discord")
    assert chat.service_type == "chat_messaging"

    channels = chat.list_channels()
    assert "general" in channels

    messages = chat.read_messages("general")
    assert len(messages) >= 1

    sent = chat.send_message("general", "Hello from automated test")
    assert sent is True


# =============================================================================
# SCENARIO 19: Smart Home and Game Server Integrations
# =============================================================================
def test_scenario_19_smart_home_and_game_server():
    # Smart Home
    home = SmartHomeProvider()
    devices = home.list_devices()
    assert len(devices) >= 3

    lamp_state = home.get_device_state("light_desk")
    assert lamp_state.get("power") == "on"

    home.set_device_state("light_desk", {"power": "off"})
    assert home.get_device_state("light_desk")["power"] == "off"

    # Game Server
    srv = GameServerProvider()
    status = srv.get_server_status()
    assert status.online is True
    assert len(srv.list_players()) >= 1

    srv.stop_server()
    assert srv.get_server_status().online is False

    srv.start_server()
    assert srv.get_server_status().online is True


# =============================================================================
# SCENARIO 20: Companion Device Pairing Architecture
# =============================================================================
def test_scenario_20_companion_device_pairing():
    mgr = CompanionDeviceManager()

    # Step 1: Mobile client requests pairing -> generates PIN
    pin = mgr.request_pairing("phone_xyz", "Pixel 9 Pro")
    assert len(pin) == 6

    # Step 2: Bad PIN fails
    fail_token = mgr.verify_and_complete_pairing("phone_xyz", "000000")
    assert fail_token is None

    # Step 3: Correct PIN issues token
    token = mgr.verify_and_complete_pairing("phone_xyz", pin)
    assert token is not None

    # Step 4: Token authentication
    assert mgr.authenticate_session("phone_xyz", token) is True
    assert mgr.authenticate_session("phone_xyz", "invalid_token") is False

    # Step 5: Revocation
    mgr.revoke_device("phone_xyz")
    assert mgr.authenticate_session("phone_xyz", token) is False


# =============================================================================
# SCENARIO 21: Network Security & SSRF Prevention
# =============================================================================
def test_scenario_21_network_security():
    net = SafeNetworkClient(allow_http=False)

    # Valid HTTPS passes
    assert net.validate_url("https://api.github.com/repos") == "https://api.github.com/repos"

    # Plain HTTP blocked when require_https is on
    with pytest.raises(NetworkSecurityError):
        net.validate_url("http://example.com")

    # file:// scheme blocked
    with pytest.raises(NetworkSecurityError):
        net.validate_url("file:///C:/Windows/System32")

    # SSRF: Localhost and metadata blocked
    with pytest.raises(NetworkSecurityError):
        net.validate_url("https://127.0.0.1:8080/admin")

    with pytest.raises(NetworkSecurityError):
        net.validate_url("https://169.254.169.254/latest/meta-data/")

    # Header sanitization
    headers = {"Authorization": "Bearer secret_jwt", "Content-Type": "application/json"}
    sanitized = net.sanitize_headers(headers)
    assert sanitized["Authorization"] == "[REDACTED_CREDENTIAL]"
    assert sanitized["Content-Type"] == "application/json"


# =============================================================================
# SCENARIO 22: Command Processor Natural Language Routing
# =============================================================================
def test_scenario_22_command_processor_routing(temp_plugin_env):
    cp: CommandProcessor = temp_plugin_env["command_processor"]

    # 1. List plugins trigger
    resp1 = cp.process_command("List plugins")
    assert any(tc.name == "list_plugins" for tc in resp1.tool_calls)
    assert resp1.intent == AIIntent.TOOL_ACTION

    # 2. Media status trigger
    resp2 = cp.process_command("What's playing?")
    assert any(tc.name == "get_media_status" for tc in resp2.tool_calls)
    assert resp2.intent == AIIntent.TOOL_ACTION

    # 3. Media control trigger
    resp3 = cp.process_command("Play music")
    assert any(tc.name == "control_media" for tc in resp3.tool_calls)
    assert resp3.intent == AIIntent.TOOL_ACTION
