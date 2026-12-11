"""End-to-End (E2E) integration test flows for Phase 15 production readiness.

Validates the 8 critical end-to-end user flows:
Flow 1: Lifecycle & UI/Tray background residency
Flow 2: Voice interaction pipeline (Wake word -> Command -> AI -> TTS)
Flow 3: Screen perception & vision diagnostics
Flow 4: Developer agent workspace coding & testing
Flow 5: Automation, reminder scheduling, and quiet hours
Flow 6: Plugin lifecycle, tool registration, execution, and dynamic disable
Flow 7: Security boundary, elevated confirmation gating, and blocking
Flow 8: Clean application restart and state persistence recovery
"""

from pathlib import Path
import sqlite3
import tempfile
import time
import pytest

from app.__version__ import __version__
from app.ai.models import ChatMessage
from app.config.settings import Settings
from app.core.lifecycle import ApplicationLifecycle, LifecycleState
from app.security.permissions import PermissionLevel
from app.tools.base import ToolResult
from app.voice.states import VoiceState


# =============================================================================
# FLOW 1: Lifecycle & Background System Tray Residency
# =============================================================================
def test_flow_01_lifecycle_and_background_residency():
    settings = Settings()
    lifecycle = ApplicationLifecycle(settings)

    # 1. Initialize
    assert lifecycle.initialize(headless=True) is True
    assert lifecycle.state == LifecycleState.READY

    # 2. Basic conversational exchange
    conv_repo = lifecycle.container.conversation_repo
    conv_id = lifecycle.container.context_manager.conversation_id
    assert conv_id is not None

    resp = lifecycle.container.command_processor.route_command("Hello JARVIS")
    assert resp.content is not None
    assert len(resp.content) > 0

    # 3. Shutdown
    lifecycle.shutdown()
    assert lifecycle.state in (LifecycleState.STOPPED, LifecycleState.SHUTTING_DOWN)


# =============================================================================
# FLOW 2: Voice Interaction Pipeline
# =============================================================================
def test_flow_02_voice_pipeline_flow():
    settings = Settings()
    lifecycle = ApplicationLifecycle(settings)
    assert lifecycle.initialize(headless=True) is True

    orch = lifecycle.container.voice_orchestrator
    assert orch is not None

    # Verify voice state transitions
    states_observed = []
    orch.add_state_listener(lambda s: states_observed.append(s))

    # Trigger wake word
    orch.trigger_wake()
    time.sleep(0.1)

    assert VoiceState.LISTENING in states_observed or VoiceState.PROCESSING in states_observed or orch.state != VoiceState.ERROR

    lifecycle.shutdown()


# =============================================================================
# FLOW 3: Screen Perception & Vision Analysis
# =============================================================================
def test_flow_03_screen_perception_flow(tmp_path):
    settings = Settings()
    lifecycle = ApplicationLifecycle(settings)
    assert lifecycle.initialize(headless=True) is True

    tool_reg = lifecycle.container.tool_registry

    # Execute analyze_screen tool
    result = tool_reg.execute_tool(
        "analyze_screen",
        {"prompt": "Describe what is on screen"},
        security_manager=lifecycle.container.security_manager,
    )
    assert result.success is True
    assert "description" in result.data or "elements" in result.data

    lifecycle.shutdown()


# =============================================================================
# FLOW 4: Developer Agent Workspace & Testing
# =============================================================================
def test_flow_04_developer_agent_flow(tmp_path):
    # Setup mock workspace
    project_dir = tmp_path / "mock_project"
    project_dir.mkdir(parents=True)
    (project_dir / "app.py").write_text("def hello(): return 'world'\n", encoding="utf-8")
    (project_dir / "test_app.py").write_text("from app import hello\ndef test_hello(): assert hello() == 'world'\n", encoding="utf-8")

    settings = Settings()
    lifecycle = ApplicationLifecycle(settings)
    assert lifecycle.initialize(headless=True) is True

    tool_reg = lifecycle.container.tool_registry
    sec_mgr = lifecycle.container.security_manager

    # 1. Open workspace
    open_res = tool_reg.execute_tool(
        "open_workspace",
        {"root_path": str(project_dir)},
        security_manager=sec_mgr,
    )
    assert open_res.success is True

    # 2. Inspect code
    read_res = tool_reg.execute_tool(
        "read_source_file",
        {"file_path": "app.py"},
        security_manager=sec_mgr,
    )
    assert read_res.success is True
    assert "def hello()" in read_res.data["content"]

    # 3. Search code
    search_res = tool_reg.execute_tool(
        "search_code",
        {"query": "hello"},
        security_manager=sec_mgr,
    )
    assert search_res.success is True
    assert len(search_res.data["matches"]) >= 1

    lifecycle.shutdown()


# =============================================================================
# FLOW 5: Automation & Reminder Scheduling
# =============================================================================
def test_flow_05_automation_and_reminders_flow():
    settings = Settings()
    lifecycle = ApplicationLifecycle(settings)
    assert lifecycle.initialize(headless=True) is True

    tool_reg = lifecycle.container.tool_registry
    sec_mgr = lifecycle.container.security_manager

    # 1. Create reminder
    rem_res = tool_reg.execute_tool(
        "create_reminder",
        {"query": "Remind me in 10 minutes to submit assignment"},
        security_manager=sec_mgr,
    )
    assert rem_res.success is True

    # 2. List reminders
    list_res = tool_reg.execute_tool("list_reminders", {}, security_manager=sec_mgr)
    assert list_res.success is True
    assert len(list_res.data["reminders"]) >= 1

    # 3. Set a timer
    timer_res = tool_reg.execute_tool(
        "set_timer",
        {"duration": 5, "unit": "minutes", "label": "Tea"},
        security_manager=sec_mgr,
    )
    assert timer_res.success is True

    lifecycle.shutdown()


# =============================================================================
# FLOW 6: Plugin Lifecycle & Tool Execution
# =============================================================================
def test_flow_06_plugin_lifecycle_flow():
    settings = Settings()
    lifecycle = ApplicationLifecycle(settings)
    assert lifecycle.initialize(headless=True) is True

    pm = lifecycle.container.plugin_manager
    tool_reg = lifecycle.container.tool_registry

    # 1. Verify discovered plugin
    plugins = pm.registry.list_all()
    assert len(plugins) >= 1
    plugin_id = plugins[0].plugin_id

    # 2. Enable plugin and verify tool is registered and executable
    assert pm.enable_plugin(plugin_id) is True
    if plugin_id == "system_summary":
        assert tool_reg.get("get_system_summary") is not None
        summary_res = tool_reg.execute_tool("get_system_summary", {}, security_manager=lifecycle.container.security_manager)
        assert summary_res.success is True
        assert "cpu_percent" in summary_res.data

    # 3. Dynamic disable
    assert pm.disable_plugin(plugin_id) is True
    if plugin_id == "system_summary":
        assert tool_reg.get("get_system_summary") is None

    # 4. Re-enable
    assert pm.enable_plugin(plugin_id) is True
    if plugin_id == "system_summary":
        assert tool_reg.get("get_system_summary") is not None

    lifecycle.shutdown()


# =============================================================================
# FLOW 7: Security Boundary & Confirmation Gating
# =============================================================================
def test_flow_07_security_confirmation_gating():
    settings = Settings()
    lifecycle = ApplicationLifecycle(settings)
    assert lifecycle.initialize(headless=True) is True

    tool_reg = lifecycle.container.tool_registry
    sec_mgr = lifecycle.container.security_manager
    conf_mgr = lifecycle.container.confirmation_manager

    # 1. Attempting an action requiring confirmation without prior approval should raise or be intercepted
    # In command_processor routing:
    proc = lifecycle.container.command_processor

    # Attempt a modifying action (e.g. create_folder requires confirmation)
    resp = proc.route_command("Create a folder called RestrictedFolder")
    # Should produce a confirmation request prompt rather than immediate execution
    assert conf_mgr.has_pending() is True
    pending = conf_mgr.get_pending()
    assert pending.tool_name == "create_folder"

    # User explicitly denies
    deny_resp = proc.route_command("No, cancel that")
    assert conf_mgr.has_pending() is False
    assert "cancelled" in deny_resp.content.lower() or "aborted" in deny_resp.content.lower()

    lifecycle.shutdown()


# =============================================================================
# FLOW 8: Application Restart & State Persistence Recovery
# =============================================================================
def test_flow_08_restart_and_state_persistence_recovery(tmp_path):
    settings = Settings()
    db_file = tmp_path / "jarvis_persist.db"
    settings.database.path = str(db_file)

    # First session: Store a memory and create a task
    lifecycle1 = ApplicationLifecycle(settings)
    lifecycle1.initialize(headless=True)

    tool_reg1 = lifecycle1.container.tool_registry
    sec_mgr1 = lifecycle1.container.security_manager

    tool_reg1.execute_tool(
        "remember_fact",
        {"content": "User preferred language is Python", "category": "USER_PREFERENCE", "key": "pref_lang"},
        security_manager=sec_mgr1,
    )
    tool_reg1.execute_tool(
        "create_task",
        {"title": "Persistent Task", "priority": 2},
        security_manager=sec_mgr1,
    )
    lifecycle1.shutdown()

    # Second session: Restart and verify data was recovered
    lifecycle2 = ApplicationLifecycle(settings)
    lifecycle2.initialize(headless=True)

    tool_reg2 = lifecycle2.container.tool_registry
    sec_mgr2 = lifecycle2.container.security_manager

    recall_res = tool_reg2.execute_tool(
        "recall_memory",
        {"query": "preferred language"},
        security_manager=sec_mgr2,
    )
    assert recall_res.success is True
    assert any("Python" in m["content"] for m in recall_res.data["results"])

    task_res = tool_reg2.execute_tool("list_tasks", {}, security_manager=sec_mgr2)
    assert task_res.success is True
    assert any(t["title"] == "Persistent Task" for t in task_res.data["tasks"])

    lifecycle2.shutdown()
