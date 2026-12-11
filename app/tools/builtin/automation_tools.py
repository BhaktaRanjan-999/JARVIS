"""Built-in tools for task management, reminders, timers, and automations."""

from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.automation.engine import AutomationEngine
from app.automation.models import TaskPriority, TaskStatus, TriggerType
from app.automation.reminders import ReminderManager
from app.automation.tasks import TaskManager
from app.automation.timers import TimerManager
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.automation")


# -----------------------------------------------------------------------------
# Task Tools
# -----------------------------------------------------------------------------

class CreateTaskInput(BaseModel):
    title: str = Field(..., description="Short title describing the task")
    description: Optional[str] = Field(default="", description="Detailed description or context")
    priority: Optional[int] = Field(default=1, ge=1, le=4, description="Priority: 1=Low, 2=Medium, 3=High, 4=Critical")
    due_date: Optional[str] = Field(default=None, description="Due date or time (ISO format or natural description)")
    recurrence: Optional[str] = None


class CreateTaskTool(BaseTool):
    """Tool to create a new task in JARVIS."""

    def __init__(self, task_manager: Optional[TaskManager] = None):
        self.task_manager = task_manager

    @property
    def name(self) -> str:
        return "create_task"

    @property
    def description(self) -> str:
        return "Create a new task with title, priority (1-4), optional due date, and description."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CreateTaskInput

    def execute(self, params: CreateTaskInput) -> ToolResult:
        if not self.task_manager:
            return ToolResult.fail("TaskManager is not available.")
        try:
            task = self.task_manager.create_task(
                title=params.title,
                priority=params.priority or 1,
                due_date=params.due_date,
                description=params.description or "",
                recurrence=params.recurrence,
            )
            return ToolResult.ok(
                data={"task_id": task.id, "title": task.title, "priority": task.priority},
                message=f"Task created successfully: '{task.title}' (ID: {task.id}, Priority: {task.priority})",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to create task: {e}")


class ListTasksInput(BaseModel):
    status: Optional[str] = Field(default=None, description="Filter by status: pending, in_progress, completed, cancelled")
    priority: Optional[int] = Field(default=None, ge=1, le=4, description="Filter by priority (1-4)")
    query: Optional[str] = Field(default=None, description="Search term for title or description")
    limit: Optional[int] = Field(default=20, ge=1, le=100)


class ListTasksTool(BaseTool):
    """Tool to list tasks."""

    def __init__(self, task_manager: Optional[TaskManager] = None):
        self.task_manager = task_manager

    @property
    def name(self) -> str:
        return "list_tasks"

    @property
    def description(self) -> str:
        return "List tasks filtered by status, priority, or search query."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListTasksInput

    def execute(self, params: ListTasksInput) -> ToolResult:
        if not self.task_manager:
            return ToolResult.fail("TaskManager is not available.")
        try:
            st = TaskStatus(params.status.lower()) if params.status else None
            tasks = self.task_manager.list_tasks(
                status=st,
                priority=params.priority,
                query=params.query,
                limit=params.limit or 20,
            )
            if not tasks:
                return ToolResult.ok(data={"tasks": []}, message="No matching tasks found.")

            summary_lines = [f"- [{t.status.value.upper()}] (P{t.priority}) {t.title} [ID: {t.id[:8]}]" for t in tasks]
            return ToolResult.ok(
                data={"tasks": [t.model_dump() for t in tasks]},
                message=f"Found {len(tasks)} tasks:\n" + "\n".join(summary_lines),
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to list tasks: {e}")


class UpdateTaskInput(BaseModel):
    task_id: str = Field(..., description="ID or ID prefix of the task")
    status: Optional[str] = Field(default=None, description="New status: completed, in_progress, cancelled, pending")
    title: Optional[str] = None
    priority: Optional[int] = None


class UpdateTaskTool(BaseTool):
    """Tool to update an existing task or mark it completed."""

    def __init__(self, task_manager: Optional[TaskManager] = None):
        self.task_manager = task_manager

    @property
    def name(self) -> str:
        return "update_task"

    @property
    def description(self) -> str:
        return "Update an existing task's status (completed, in_progress, cancelled) or title/priority."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return UpdateTaskInput

    def execute(self, params: UpdateTaskInput) -> ToolResult:
        if not self.task_manager:
            return ToolResult.fail("TaskManager is not available.")
        try:
            target_id = params.task_id
            # Resolve prefix if partial UUID
            if len(target_id) < 32:
                all_tasks = self.task_manager.list_tasks(limit=100)
                matched = [t for t in all_tasks if t.id.startswith(target_id)]
                if matched:
                    target_id = matched[0].id

            if params.status:
                st = TaskStatus(params.status.lower())
                updated = self.task_manager.update_task_status(target_id, st)
            else:
                ok = self.task_manager.repository.update_task(
                    target_id,
                    title=params.title,
                    priority=params.priority,
                )
                updated = self.task_manager.get_task(target_id) if ok else None

            if not updated:
                return ToolResult.fail(f"Task with ID '{params.task_id}' not found.")

            return ToolResult.ok(
                data=updated.model_dump(),
                message=f"Task '{updated.title}' updated (Status: {updated.status.value}).",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to update task: {e}")


# -----------------------------------------------------------------------------
# Reminder Tools
# -----------------------------------------------------------------------------

class CreateReminderInput(BaseModel):
    query: str = Field(..., description="Reminder command in natural language, e.g. 'Remind me tomorrow at 9 AM to submit report'")
    notification_type: Optional[str] = Field(default="both", description="Delivery type: desktop, voice, both")


class CreateReminderTool(BaseTool):
    """Tool to create a scheduled reminder."""

    def __init__(self, reminder_manager: Optional[ReminderManager] = None):
        self.reminder_manager = reminder_manager

    @property
    def name(self) -> str:
        return "create_reminder"

    @property
    def description(self) -> str:
        return "Create a scheduled reminder using natural language (e.g. 'Remind me in 30 minutes to drink water', 'Remind me tomorrow at 9 AM to submit assignment')."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CreateReminderInput

    def execute(self, params: CreateReminderInput) -> ToolResult:
        if not self.reminder_manager:
            return ToolResult.fail("ReminderManager is not available.")
        try:
            reminder, prompt = self.reminder_manager.create_reminder_from_natural_language(
                command_text=params.query,
                notification_type=params.notification_type or "both",
            )
            if prompt:
                return ToolResult.ok(data={"ambiguous": True, "clarification_needed": True}, message=prompt)

            if not reminder:
                return ToolResult.fail("Failed to parse reminder time.")

            return ToolResult.ok(
                data=reminder.model_dump(),
                message=f"I've set a reminder: '{reminder.title}' for {reminder.due_at_local} (ID: {reminder.id[:8]}).",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to create reminder: {e}")


class ListRemindersInput(BaseModel):
    limit: Optional[int] = Field(default=20, ge=1, le=100)


class ListRemindersTool(BaseTool):
    """Tool to list scheduled reminders."""

    def __init__(self, reminder_manager: Optional[ReminderManager] = None):
        self.reminder_manager = reminder_manager

    @property
    def name(self) -> str:
        return "list_reminders"

    @property
    def description(self) -> str:
        return "List active and scheduled reminders."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListRemindersInput

    def execute(self, params: ListRemindersInput) -> ToolResult:
        if not self.reminder_manager:
            return ToolResult.fail("ReminderManager is not available.")
        try:
            reminders = self.reminder_manager.list_reminders(limit=params.limit or 20)
            if not reminders:
                return ToolResult.ok(data={"reminders": []}, message="You have no active reminders.")

            lines = [f"- {r.title} at {r.due_at_local} [{r.status.value.upper()}, ID: {r.id[:8]}]" for r in reminders]
            return ToolResult.ok(
                data={"reminders": [r.model_dump() for r in reminders]},
                message=f"You have {len(reminders)} reminders:\n" + "\n".join(lines),
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to list reminders: {e}")


class CancelReminderInput(BaseModel):
    reminder_id: str = Field(..., description="Reminder ID or prefix, or reminder title to cancel")


class CancelReminderTool(BaseTool):
    """Tool to cancel a scheduled reminder."""

    def __init__(self, reminder_manager: Optional[ReminderManager] = None):
        self.reminder_manager = reminder_manager

    @property
    def name(self) -> str:
        return "cancel_reminder"

    @property
    def description(self) -> str:
        return "Cancel or dismiss an active reminder by ID or title."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CancelReminderInput

    def execute(self, params: CancelReminderInput) -> ToolResult:
        if not self.reminder_manager:
            return ToolResult.fail("ReminderManager is not available.")
        try:
            target = params.reminder_id.strip()
            all_rems = self.reminder_manager.list_reminders(limit=100)
            matched = [r for r in all_rems if r.id.startswith(target) or target.lower() in r.title.lower()]
            if not matched:
                return ToolResult.fail(f"Could not find reminder matching '{params.reminder_id}'.")

            rem = matched[0]
            self.reminder_manager.cancel(rem.id)
            return ToolResult.ok(data={"cancelled_id": rem.id}, message=f"Cancelled reminder: '{rem.title}'.")
        except Exception as e:
            return ToolResult.fail(f"Failed to cancel reminder: {e}")


# -----------------------------------------------------------------------------
# Timer Tools
# -----------------------------------------------------------------------------

class SetTimerInput(BaseModel):
    duration: float = Field(..., description="Duration value (in minutes by default, or seconds if unit specified)")
    unit: Optional[str] = Field(default="minutes", description="Unit: 'seconds', 'minutes', 'hours'")
    label: Optional[str] = Field(default="Timer", description="Optional label for the timer")


class SetTimerTool(BaseTool):
    """Tool to set a countdown timer."""

    def __init__(self, timer_manager: Optional[TimerManager] = None):
        self.timer_manager = timer_manager

    @property
    def name(self) -> str:
        return "set_timer"

    @property
    def description(self) -> str:
        return "Set a countdown timer with duration in minutes or seconds and optional label (e.g. 15 minutes for cooking)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return SetTimerInput

    def execute(self, params: SetTimerInput) -> ToolResult:
        if not self.timer_manager:
            return ToolResult.fail("TimerManager is not available.")
        try:
            u = (params.unit or "minutes").lower()
            if u.startswith("sec"):
                duration_sec = params.duration
            elif u.startswith("hour") or u.startswith("hr"):
                duration_sec = params.duration * 3600
            else:
                duration_sec = params.duration * 60

            timer = self.timer_manager.start_timer(label=params.label or "Timer", duration_seconds=duration_sec)
            return ToolResult.ok(
                data=timer.model_dump(),
                message=f"Timer set for {params.duration} {u} ({timer.label}, ID: {timer.id[:8]}).",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to set timer: {e}")


class ListTimersInput(BaseModel):
    pass


class ListTimersTool(BaseTool):
    """Tool to list running countdown timers."""

    def __init__(self, timer_manager: Optional[TimerManager] = None):
        self.timer_manager = timer_manager

    @property
    def name(self) -> str:
        return "list_timers"

    @property
    def description(self) -> str:
        return "List all active countdown timers."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListTimersInput

    def execute(self, params: ListTimersInput) -> ToolResult:
        if not self.timer_manager:
            return ToolResult.fail("TimerManager is not available.")
        try:
            timers = self.timer_manager.list_active_timers()
            if not timers:
                return ToolResult.ok(data={"timers": []}, message="No active timers running.")

            lines = [f"- {t.label}: {t.remaining_seconds:.1f}s remaining (ID: {t.id[:8]})" for t in timers]
            return ToolResult.ok(
                data={"timers": [t.model_dump() for t in timers]},
                message=f"Active timers ({len(timers)}):\n" + "\n".join(lines),
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to list timers: {e}")


class CancelTimerInput(BaseModel):
    timer_id: str = Field(..., description="Timer ID or prefix to cancel")


class CancelTimerTool(BaseTool):
    """Tool to cancel an active timer."""

    def __init__(self, timer_manager: Optional[TimerManager] = None):
        self.timer_manager = timer_manager

    @property
    def name(self) -> str:
        return "cancel_timer"

    @property
    def description(self) -> str:
        return "Cancel an active countdown timer by ID."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CancelTimerInput

    def execute(self, params: CancelTimerInput) -> ToolResult:
        if not self.timer_manager:
            return ToolResult.fail("TimerManager is not available.")
        try:
            target = params.timer_id.strip()
            all_timers = self.timer_manager.list_active_timers()
            matched = [t for t in all_timers if t.id.startswith(target) or target.lower() in t.label.lower()]
            if not matched:
                return ToolResult.fail(f"No active timer found matching '{params.timer_id}'.")

            t = matched[0]
            self.timer_manager.cancel_timer(t.id)
            return ToolResult.ok(data={"cancelled_id": t.id}, message=f"Cancelled timer '{t.label}'.")
        except Exception as e:
            return ToolResult.fail(f"Failed to cancel timer: {e}")


# -----------------------------------------------------------------------------
# Automation Rules Tools
# -----------------------------------------------------------------------------

class CreateAutomationInput(BaseModel):
    name: str = Field(..., description="Unique name for the automation rule")
    trigger_type: str = Field(..., description="Trigger type: time, interval, cron, system_event, custom_condition")
    action_type: str = Field(..., description="Action type: notification, voice, tool, launch_app, open_url")
    action_payload: dict[str, Any] = Field(default_factory=dict, description="Configuration for the action")
    trigger_config: Optional[dict[str, Any]] = Field(default_factory=dict)
    condition_config: Optional[dict[str, Any]] = Field(default_factory=dict)
    description: Optional[str] = ""


class CreateAutomationTool(BaseTool):
    """Tool to register an automated rule with trigger, condition, and safe action."""

    def __init__(self, automation_engine: Optional[AutomationEngine] = None):
        self.automation_engine = automation_engine

    @property
    def name(self) -> str:
        return "create_automation"

    @property
    def description(self) -> str:
        return "Create an automation rule with Trigger, Condition, and Action (requires confirmation)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return CreateAutomationInput

    def execute(self, params: CreateAutomationInput) -> ToolResult:
        if not self.automation_engine:
            return ToolResult.fail("AutomationEngine is not available.")
        try:
            tt = TriggerType(params.trigger_type.lower())
            act_cfg = dict(params.action_payload)
            act_cfg["type"] = params.action_type.lower()

            rule = self.automation_engine.create_rule(
                name=params.name,
                trigger_type=tt,
                description=params.description or "",
                trigger_config=params.trigger_config or {},
                condition_config=params.condition_config or {},
                action_config=act_cfg,
            )
            return ToolResult.ok(
                data=rule.model_dump(),
                message=f"Automation rule '{rule.name}' created successfully (Trigger: {rule.trigger_type.value}, Action: {params.action_type}).",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to create automation rule: {e}")


class ListAutomationsInput(BaseModel):
    enabled_only: Optional[bool] = False


class ListAutomationsTool(BaseTool):
    """Tool to list registered automations."""

    def __init__(self, automation_engine: Optional[AutomationEngine] = None):
        self.automation_engine = automation_engine

    @property
    def name(self) -> str:
        return "list_automations"

    @property
    def description(self) -> str:
        return "List all registered automation rules and execution states."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListAutomationsInput

    def execute(self, params: ListAutomationsInput) -> ToolResult:
        if not self.automation_engine:
            return ToolResult.fail("AutomationEngine is not available.")
        try:
            rules = self.automation_engine.list_rules(enabled_only=bool(params.enabled_only))
            if not rules:
                return ToolResult.ok(data={"rules": []}, message="No automation rules configured.")

            lines = [f"- {r.name} [{'ENABLED' if r.enabled else 'DISABLED'}, Trigger: {r.trigger_type.value}, Runs: {r.run_count}]" for r in rules]
            return ToolResult.ok(
                data={"rules": [r.model_dump() for r in rules]},
                message=f"Registered automations ({len(rules)}):\n" + "\n".join(lines),
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to list automations: {e}")
