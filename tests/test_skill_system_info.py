"""Tests for Skill 2: System Information Tool."""

import pytest
from app.security.permissions import PermissionLevel
from app.tools.builtin.system_info import SystemInfoInput, SystemInfoTool


def test_system_info_tool_metadata():
    """Verify system info tool metadata and required permissions."""
    tool = SystemInfoTool()
    assert tool.name == "system_info"
    assert tool.required_permission == PermissionLevel.READ
    assert tool.input_schema == SystemInfoInput


def test_system_info_tool_execute_all():
    """Verify execution with category='all' returns comprehensive metrics."""
    tool = SystemInfoTool()
    res = tool.execute(SystemInfoInput(category="all", include_python=True))
    assert res.success is True
    data = res.data
    assert "os" in data
    assert "hostname" in data
    assert "cpu" in data
    assert "memory" in data
    assert "disk" in data
    assert "battery" in data
    assert "network" in data
    assert "python_version" in data

    # Verify CPU structure
    assert "usage_percent" in data["cpu"]
    assert "logical_cores" in data["cpu"]

    # Verify Memory structure
    assert "total_mb" in data["memory"]
    assert "percent_used" in data["memory"]

    # Verify Disk structure
    assert "total_gb" in data["disk"]
    assert "percent_used" in data["disk"]


def test_system_info_tool_categories():
    """Verify individual categories can be queried independently."""
    tool = SystemInfoTool()

    # CPU only
    res_cpu = tool.execute(SystemInfoInput(category="cpu", include_python=False))
    assert res_cpu.success is True
    assert "cpu" in res_cpu.data
    assert "memory" not in res_cpu.data

    # Memory only
    res_mem = tool.execute(SystemInfoInput(category="memory", include_python=False))
    assert res_mem.success is True
    assert "memory" in res_mem.data
    assert "cpu" not in res_mem.data

    # Disk only
    res_disk = tool.execute(SystemInfoInput(category="disk", include_python=False))
    assert res_disk.success is True
    assert "disk" in res_disk.data

    # Battery only
    res_bat = tool.execute(SystemInfoInput(category="battery", include_python=False))
    assert res_bat.success is True
    assert "battery" in res_bat.data
    assert "has_battery" in res_bat.data["battery"]

    # Network only
    res_net = tool.execute(SystemInfoInput(category="network", include_python=False))
    assert res_net.success is True
    assert "network" in res_net.data
    assert "local_ip" in res_net.data["network"]


def test_system_info_tool_run_validation():
    """Verify run() method validates parameters correctly."""
    tool = SystemInfoTool()
    res = tool.run({"category": "os", "include_python": True})
    assert res.success is True
    assert "os" in res.data
    assert "python_version" in res.data
