"""Comprehensive tests for Automatic Windows Application Catalog and Discovery."""

import os
from pathlib import Path
import pytest

from app.security.permissions import PermissionLevel
from app.system.app_discovery import DiscoveredApp, WindowsAppDiscovery
from app.tools.builtin.app_launcher import (
    ControlledAppRegistry,
    LaunchAppInput,
    LaunchAppTool,
    ListInstalledAppsInput,
    ListInstalledAppsTool,
)
from app.tools.builtin.window_manager import WindowInfo, WindowManagerBackend


def test_windows_app_discovery_filters_dangerous_and_uninstallers(tmp_path):
    """Verify target validation rules filter out scripts, non-exes, and uninstallers."""
    # 1. Dangerous scripts
    for ext in [".bat", ".cmd", ".vbs", ".ps1", ".url", ".txt", ".sh"]:
        bad_file = tmp_path / f"malicious{ext}"
        bad_file.write_text("evil")
        valid, reason = WindowsAppDiscovery.is_valid_target(str(bad_file), "Malicious Script")
        assert valid is False
        assert "extension" in reason.lower() or "only executable" in reason.lower()

    # 2. Uninstallers by name
    unins_file = tmp_path / "uninstall.exe"
    unins_file.write_bytes(b"MZ\x00")
    valid, reason = WindowsAppDiscovery.is_valid_target(str(unins_file), "Uninstall My Program")
    assert valid is False
    assert "uninstaller" in reason.lower()

    unins_file2 = tmp_path / "unins000.exe"
    unins_file2.write_bytes(b"MZ\x00")
    valid2, reason2 = WindowsAppDiscovery.is_valid_target(str(unins_file2), "My Program")
    assert valid2 is False
    assert "uninstaller" in reason2.lower()

    # 3. Legitimate executable
    good_exe = tmp_path / "awesome_app.exe"
    good_exe.write_bytes(b"MZ\x00")
    valid3, reason3 = WindowsAppDiscovery.is_valid_target(str(good_exe), "Awesome App")
    assert valid3 is True
    assert reason3 == ""


def test_alias_generation():
    """Verify deterministic alias generation for standard and specialized desktop applications."""
    # Opera GX Browser
    aliases = WindowsAppDiscovery.generate_aliases(
        "Opera GX Browser", r"C:\Users\Asus\AppData\Local\Programs\Opera GX\opera.exe"
    )
    assert "opera gx" in aliases
    assert "opera" in aliases
    assert "opera gx browser" in aliases

    # Visual Studio Code
    code_aliases = WindowsAppDiscovery.generate_aliases(
        "Visual Studio Code", r"C:\Users\Asus\AppData\Local\Programs\Microsoft VS Code\Code.exe"
    )
    assert "vscode" in code_aliases
    assert "vs code" in code_aliases
    assert "code" in code_aliases
    assert "visual studio code" in code_aliases

    # Chrome
    chrome_aliases = WindowsAppDiscovery.generate_aliases(
        "Google Chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    )
    assert "chrome" in chrome_aliases
    assert "google chrome" in chrome_aliases

    # Valorant
    val_aliases = WindowsAppDiscovery.generate_aliases(
        "VALORANT", r"D:\Riot Games\Riot Client\RiotClientServices.exe"
    )
    assert "valorant" in val_aliases


def test_real_system_application_discovery():
    """Verify that discovery identifies installed applications on this Windows system."""
    catalog = ControlledAppRegistry.get_catalog()
    assert len(catalog) > 0

    app_names = [a.display_name.lower() for a in catalog]
    app_exes = [Path(a.executable).name.lower() for a in catalog]

    # Verify standard built-in or discovered system apps exist
    assert any("notepad" in name or "notepad.exe" in exe for name, exe in zip(app_names, app_exes))
    assert any("calc" in name or "calc.exe" in exe for name, exe in zip(app_names, app_exes))


def test_resolve_opera_gx_if_installed():
    """Verify Opera GX resolution and alias mapping."""
    catalog = ControlledAppRegistry.get_catalog()
    has_opera = any("opera" in a.display_name.lower() or "opera" in a.executable.lower() for a in catalog)
    if has_opera:
        approved, target, reason = ControlledAppRegistry.resolve_app("Opera GX")
        assert approved is True
        assert "opera.exe" in target.lower()

        approved2, target2, _ = ControlledAppRegistry.resolve_app("opera")
        assert approved2 is True
        assert "opera.exe" in target2.lower()


def test_resolve_valorant_with_arguments_if_installed():
    """Verify VALORANT resolution preserves launch arguments and working directory."""
    catalog = ControlledAppRegistry.get_catalog()
    has_valorant = any("valorant" in a.display_name.lower() for a in catalog)
    if has_valorant:
        approved, app_details, reason = ControlledAppRegistry.resolve_app_details("VALORANT")
        assert approved is True
        assert app_details is not None
        assert "riotclientservices.exe" in app_details.executable.lower()
        assert "--launch-product=valorant" in app_details.arguments

        tool = LaunchAppTool()
        res = tool.execute(LaunchAppInput(app_name="VALORANT", dry_run=True))
        assert res.success is True
        assert res.data["status"] == "launched"
        assert "--launch-product=valorant" in res.data["arguments"]
        assert res.data["working_directory"] is not None


def test_ambiguous_alias_detection(monkeypatch, tmp_path):
    """Verify that conflicting aliases trigger an ambiguity error rather than guessing."""
    exe1 = tmp_path / "alpha.exe"
    exe1.write_bytes(b"MZ\x00")
    exe2 = tmp_path / "beta.exe"
    exe2.write_bytes(b"MZ\x00")

    app1 = DiscoveredApp(
        app_id="product_alpha",
        display_name="Product Alpha",
        executable=str(exe1),
        aliases=["product", "alpha"],
    )
    app2 = DiscoveredApp(
        app_id="product_beta",
        display_name="Product Beta",
        executable=str(exe2),
        aliases=["product", "beta"],
    )

    ControlledAppRegistry.initialize_catalog()

    # Mock catalog
    monkeypatch.setattr(ControlledAppRegistry, "_catalog", [app1, app2])
    monkeypatch.setattr(ControlledAppRegistry, "_alias_index", {
        "product": [app1, app2],
        "alpha": [app1],
        "beta": [app2],
    })

    # Unambiguous
    approved_a, target_a, _ = ControlledAppRegistry.resolve_app("alpha")
    assert approved_a is True
    assert "alpha.exe" in target_a

    approved_b, target_b, _ = ControlledAppRegistry.resolve_app("beta")
    assert approved_b is True
    assert "beta.exe" in target_b

    # Ambiguous query "product"
    approved_ambig, target_ambig, reason = ControlledAppRegistry.resolve_app("product")
    assert approved_ambig is False
    assert target_ambig == ""
    assert "ambiguous" in reason.lower()
    assert "Product Alpha" in reason and "Product Beta" in reason


def test_launch_app_tool_dry_run_with_custom_arguments():
    """Verify LaunchAppTool merges default and custom arguments safely."""
    tool = LaunchAppTool()
    res = tool.execute(LaunchAppInput(app_name="notepad", arguments="file.txt", dry_run=True))
    assert res.success is True
    assert "notepad.exe" in res.data["target"].lower()
    assert "file.txt" in res.data["arguments"]
    assert res.data["dry_run"] is True


def test_list_installed_apps_tool():
    """Verify ListInstalledAppsTool filters and lists catalog apps."""
    tool = ListInstalledAppsTool()
    assert tool.name == "list_installed_apps"
    assert tool.required_permission == PermissionLevel.READ

    # List all
    res = tool.execute(ListInstalledAppsInput(limit=10))
    assert res.success is True
    assert len(res.data["apps"]) <= 10
    assert res.data["total_found"] > 0

    # Filter
    res_filter = tool.execute(ListInstalledAppsInput(filter="note", limit=5))
    assert res_filter.success is True
    for app in res_filter.data["apps"]:
        assert "note" in app["display_name"].lower() or any("note" in a for a in app["aliases"])


def test_window_manager_process_name_matching():
    """Verify WindowManagerBackend matches target window by process name fallback."""
    mock_window = WindowInfo(
        hwnd=4001,
        title="Untitled Window Without App Name",
        process_id=9001,
        process_name="opera.exe",
        is_visible=True,
    )
    WindowManagerBackend.set_mock_windows([mock_window])

    try:
        # Match by process name
        found = WindowManagerBackend.find_target_window(title="opera")
        assert found is not None
        assert found.hwnd == 4001
        assert found.process_name == "opera.exe"
    finally:
        WindowManagerBackend.set_mock_windows(None)


def test_refresh_catalog_functionality():
    """Verify refresh_catalog forces re-scan and returns valid count."""
    count = ControlledAppRegistry.refresh_catalog()
    assert count > 0


def test_tool_permission_and_metadata():
    """Verify tool permissions and metadata requirements."""
    launch_tool = LaunchAppTool()
    assert launch_tool.required_permission == PermissionLevel.SAFE_EXECUTE
    assert launch_tool.name == "launch_app"

    list_tool = ListInstalledAppsTool()
    assert list_tool.required_permission == PermissionLevel.READ
    assert list_tool.name == "list_installed_apps"


def test_direct_execution_of_arbitrary_unregistered_path_blocked(tmp_path):
    """Verify arbitrary paths outside registered apps and allowed dirs are blocked."""
    fake_exe = tmp_path / "sneaky.exe"
    fake_exe.write_bytes(b"MZ\x90")
    approved, target, reason = ControlledAppRegistry.resolve_app(str(fake_exe))
    assert approved is False
    assert target == ""
    assert "not located in an approved" in reason.lower()


def test_disabled_application_cannot_launch():
    """Verify disabled applications in the catalog are rejected with an informative error."""
    ControlledAppRegistry.initialize_catalog()
    catalog = ControlledAppRegistry.get_catalog()
    assert len(catalog) > 0

    first_app = catalog[0]
    app_id = first_app.app_id

    # Disable it
    ControlledAppRegistry.disable_app(app_id)
    assert first_app.enabled is False

    # Attempt to resolve
    approved, app_details, reason = ControlledAppRegistry.resolve_app_details(first_app.display_name)
    assert approved is False
    assert "disabled" in reason.lower()

    # Re-enable it
    ControlledAppRegistry.enable_app(app_id)
    assert first_app.enabled is True


def test_list_installed_apps_enable_disable_action():
    """Verify ListInstalledAppsTool supports enable, disable, and refresh actions."""
    tool = ListInstalledAppsTool()

    # Refresh
    ref_res = tool.execute(ListInstalledAppsInput(action="refresh"))
    assert ref_res.success is True
    assert ref_res.data["total_found"] > 0

    # Disable
    catalog = ControlledAppRegistry.get_catalog()
    test_app = catalog[0].app_id
    dis_res = tool.execute(ListInstalledAppsInput(action="disable", target_app=test_app))
    assert dis_res.success is True
    assert dis_res.data["enabled"] is False

    # Enable
    en_res = tool.execute(ListInstalledAppsInput(action="enable", target_app=test_app))
    assert en_res.success is True
    assert en_res.data["enabled"] is True


def test_no_shell_execution_invoked(monkeypatch, tmp_path):
    """Verify LaunchAppTool strictly invokes subprocess.Popen with shell=False."""
    import subprocess

    captured_kwargs = {}

    def mock_popen(cmd, **kwargs):
        captured_kwargs.update(kwargs)
        captured_kwargs["cmd"] = cmd
        class DummyProcess:
            pid = 12345
        return DummyProcess()

    monkeypatch.setattr(subprocess, "Popen", mock_popen)

    tool = LaunchAppTool()
    res = tool.execute(LaunchAppInput(app_name="notepad", dry_run=False))
    assert res.success is True
    assert captured_kwargs.get("shell") is False


