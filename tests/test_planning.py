"""Tests for multi-step task planning, explicit step modeling, and plan execution."""

import pytest
from app.ai.models import AIIntent, RouterResponse
from app.ai.planning import Plan, PlanExecutor, PlanStatus, PlanStep, StepStatus
from app.ai.providers.mock import MockAIProvider
from app.ai.router import ToolRouter
from app.config.settings import SecuritySettings
from app.security.policy import SecurityManager
from app.tools.builtin.app_control import LaunchAppTool
from app.tools.builtin.browser import BrowserNavigateTool, BrowserSearchTool
from app.tools.registry import ToolRegistry


@pytest.fixture
def planning_setup():
    registry = ToolRegistry()
    registry.register(LaunchAppTool())
    registry.register(BrowserNavigateTool())
    registry.register(BrowserSearchTool())

    sec_settings = SecuritySettings(default_permission="SAFE_EXECUTE")
    security_mgr = SecurityManager(settings=sec_settings)
    mock_ai = MockAIProvider()

    router = ToolRouter(
        ai_provider=mock_ai,
        tool_registry=registry,
        security_manager=security_mgr,
    )
    return {"router": router, "registry": registry, "security_mgr": security_mgr}


def test_multi_step_plan_execution_chrome_search_fastapi(planning_setup):
    """Verify execution of multi-step task: 'Open Chrome and search for FastAPI'."""
    router = planning_setup["router"]

    response: RouterResponse = router.route_command("Open Chrome and search for FastAPI")

    assert response.intent == AIIntent.MULTI_STEP_PLAN
    assert response.plan is not None

    plan: Plan = response.plan
    assert plan.status == PlanStatus.COMPLETED
    assert len(plan.steps) == 3

    # Step 1: Launch browser
    step1 = plan.steps[0]
    assert step1.step_number == 1
    assert step1.tool_name == "launch_app"
    assert step1.tool_arguments["app_name"] == "chrome"
    assert step1.status == StepStatus.COMPLETED
    assert step1.result["status"] == "launched"

    # Step 2: Navigate
    step2 = plan.steps[1]
    assert step2.step_number == 2
    assert step2.tool_name == "browser_navigate"
    assert step2.status == StepStatus.COMPLETED
    assert step2.result["status"] == "navigated"

    # Step 3: Search
    step3 = plan.steps[2]
    assert step3.step_number == 3
    assert step3.tool_name == "browser_search"
    assert "FastAPI" in step3.tool_arguments["query"]
    assert step3.status == StepStatus.COMPLETED
    assert step3.result["status"] == "searched"

    # Verify summary string
    summary = plan.summary()
    assert "[✓] 1." in summary
    assert "[✓] 2." in summary
    assert "[✓] 3." in summary


def test_plan_step_failure_halts_subsequent_steps(planning_setup):
    """Verify that if a step fails, subsequent steps are not executed and plan status is FAILED."""
    registry = planning_setup["registry"]
    security_mgr = planning_setup["security_mgr"]

    # Construct plan where second step calls an invalid/missing tool
    plan = Plan(
        goal="Two-step task with failure",
        steps=[
            PlanStep(step_number=1, description="Step 1 OK", tool_name="launch_app", tool_arguments={"app_name": "notepad"}),
            PlanStep(step_number=2, description="Step 2 Fail", tool_name="nonexistent_tool", tool_arguments={}),
            PlanStep(step_number=3, description="Step 3 Never Run", tool_name="launch_app", tool_arguments={"app_name": "calc"}),
        ],
    )

    executor = PlanExecutor(tool_registry=registry, security_manager=security_mgr)
    executed_plan = executor.execute_plan(plan)

    assert executed_plan.status == PlanStatus.FAILED
    assert executed_plan.steps[0].status == StepStatus.COMPLETED
    assert executed_plan.steps[1].status == StepStatus.FAILED
    assert executed_plan.steps[2].status == StepStatus.PENDING


def test_plan_executor_listeners(planning_setup):
    """Verify plan progress notifications are emitted for each step."""
    registry = planning_setup["registry"]
    executor = PlanExecutor(tool_registry=registry)

    notifications = []
    executor.add_listener(lambda p, s: notifications.append((s.step_number, s.status)))

    plan = Plan(
        goal="Notify test",
        steps=[
            PlanStep(step_number=1, description="Step 1", tool_name="launch_app", tool_arguments={"app_name": "notepad"}),
        ],
    )
    executor.execute_plan(plan)

    # Should notify RUNNING then COMPLETED
    statuses = [s for _, s in notifications]
    assert StepStatus.RUNNING in statuses
    assert StepStatus.COMPLETED in statuses
