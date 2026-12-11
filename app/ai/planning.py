"""Explicit multi-step task planning models and execution engine."""

from enum import Enum
from typing import Any, Callable, Optional
import uuid
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.policy import SecurityManager
from app.tools.base import ToolResult
from app.tools.registry import ToolRegistry

logger = get_logger("ai.planning")


class StepStatus(str, Enum):
    """Execution status of an individual plan step."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    WAITING_CONFIRMATION = "waiting_confirmation"


class PlanStatus(str, Enum):
    """Overall status of a multi-step execution plan."""
    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    WAITING_CONFIRMATION = "waiting_confirmation"


class PlanStep(BaseModel):
    """An explicit, observable step in a multi-step task plan."""
    step_number: int = Field(..., description="1-indexed sequence number of the step")
    description: str = Field(..., description="Human and model readable description of the action")
    tool_name: str = Field(..., description="Target tool identifier to invoke for this step")
    tool_arguments: dict[str, Any] = Field(default_factory=dict, description="Parameters to pass to the tool")
    status: StepStatus = Field(default=StepStatus.PENDING, description="Current status of this step")
    result: Optional[Any] = Field(default=None, description="Result data if execution succeeded")
    error: Optional[str] = Field(default=None, description="Error message if execution failed")


class Plan(BaseModel):
    """A structured sequence of explicit steps designed to achieve a user goal."""
    id: str = Field(default_factory=lambda: f"plan_{uuid.uuid4().hex[:10]}", description="Unique plan ID")
    goal: str = Field(..., description="Original user goal (e.g. 'Open Chrome and search for FastAPI')")
    steps: list[PlanStep] = Field(..., description="Ordered list of steps to execute")
    status: PlanStatus = Field(default=PlanStatus.CREATED, description="Overall status of the plan")
    current_step_index: int = Field(default=0, description="Index of the currently active or next step")

    def get_current_step(self) -> Optional[PlanStep]:
        if 0 <= self.current_step_index < len(self.steps):
            return self.steps[self.current_step_index]
        return None

    def summary(self) -> str:
        """Produce a human-readable summary of the plan and current step progress."""
        lines = [f"Plan for: '{self.goal}' [Status: {self.status.value.upper()}]"]
        for step in self.steps:
            mark = {
                StepStatus.COMPLETED: "[✓]",
                StepStatus.RUNNING: "[▶]",
                StepStatus.FAILED: "[✗]",
                StepStatus.PENDING: "[ ]",
                StepStatus.WAITING_CONFIRMATION: "[?]",
                StepStatus.SKIPPED: "[-]",
            }.get(step.status, "[ ]")
            lines.append(f"  {mark} {step.step_number}. {step.description} ({step.tool_name})")
        return "\n".join(lines)


class PlanExecutor:
    """Executes multi-step plans sequentially through registered tools and security policies."""

    def __init__(
        self,
        tool_registry: ToolRegistry,
        security_manager: Optional[SecurityManager] = None,
    ):
        self.tool_registry = tool_registry
        self.security_manager = security_manager
        self._listeners: list[Callable[[Plan, PlanStep], None]] = []

    def add_listener(self, listener: Callable[[Plan, PlanStep], None]) -> None:
        """Register a callback for step status updates (useful for UI HUD or Tray)."""
        self._listeners.append(listener)

    def _notify(self, plan: Plan, step: PlanStep) -> None:
        for listener in self._listeners:
            try:
                listener(plan, step)
            except Exception as e:
                logger.error(f"Error notifying plan listener: {e}", event="plan_listener_error")

    def execute_plan(self, plan: Plan) -> Plan:
        """Execute all steps in the plan sequentially with safety checks."""
        logger.info(f"Starting execution of plan: '{plan.goal}' ({len(plan.steps)} steps)", event="plan_start")
        plan.status = PlanStatus.RUNNING

        for idx, step in enumerate(plan.steps):
            plan.current_step_index = idx
            step.status = StepStatus.RUNNING
            self._notify(plan, step)

            logger.info(
                f"Executing step {step.step_number}/{len(plan.steps)}: '{step.description}'",
                event="plan_step_executing",
                step=step.step_number,
                tool=step.tool_name,
            )

            # Route through tool registry with security manager
            result: ToolResult = self.tool_registry.execute_tool(
                name=step.tool_name,
                arguments=step.tool_arguments,
                security_manager=self.security_manager,
            )

            if not result.success:
                step.status = StepStatus.FAILED
                step.error = result.error or "Step execution failed."
                plan.status = PlanStatus.FAILED
                self._notify(plan, step)
                logger.error(
                    f"Plan step {step.step_number} failed: {step.error}",
                    event="plan_step_failed",
                )
                return plan

            step.status = StepStatus.COMPLETED
            step.result = result.data
            self._notify(plan, step)
            logger.info(f"Plan step {step.step_number} completed.", event="plan_step_completed")

        plan.status = PlanStatus.COMPLETED
        plan.current_step_index = len(plan.steps)
        logger.info(f"Plan completed successfully: '{plan.goal}'", event="plan_completed")
        return plan
