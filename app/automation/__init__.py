"""Automation, tasks, reminders, timers, and scheduling package."""

from app.automation.actions import ActionDispatcher
from app.automation.conditions import ConditionEvaluator
from app.automation.engine import AutomationEngine
from app.automation.models import (
    AutomationRule,
    Reminder,
    ReminderStatus,
    Task,
    TaskPriority,
    TaskStatus,
    Timer,
    TimerStatus,
    TriggerType,
)
from app.automation.reminders import ReminderManager
from app.automation.scheduler import BackgroundSchedulerService, MissedJobPolicy
from app.automation.tasks import TaskManager
from app.automation.time_parser import NaturalTimeParser, ParseResult
from app.automation.timers import TimerManager
from app.automation.triggers import TriggerEvaluator

__all__ = [
    "ActionDispatcher",
    "AutomationEngine",
    "AutomationRule",
    "BackgroundSchedulerService",
    "ConditionEvaluator",
    "MissedJobPolicy",
    "NaturalTimeParser",
    "ParseResult",
    "Reminder",
    "ReminderManager",
    "ReminderStatus",
    "Task",
    "TaskManager",
    "TaskPriority",
    "TaskStatus",
    "Timer",
    "TimerManager",
    "TimerStatus",
    "TriggerEvaluator",
    "TriggerType",
]
