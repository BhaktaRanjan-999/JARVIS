"""Data models for tasks, reminders, timers, and automations."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid
from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class TaskPriority(int, Enum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


class Task(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str = ""
    status: TaskStatus = TaskStatus.PENDING
    priority: int = 1
    due_date: Optional[str] = None
    completion_date: Optional[str] = None
    recurrence: Optional[str] = None
    source: str = "user"
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ReminderStatus(str, Enum):
    SCHEDULED = "scheduled"
    TRIGGERED = "triggered"
    DISMISSED = "dismissed"
    SNOOZED = "snoozed"
    CANCELLED = "cancelled"


class Reminder(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    due_at: str
    due_at_local: str
    recurrence: Optional[str] = None
    status: ReminderStatus = ReminderStatus.SCHEDULED
    notification_type: str = "both"  # desktop, voice, both
    snooze_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TimerStatus(str, Enum):
    RUNNING = "running"
    PAUSED = "paused"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class Timer(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    label: str
    duration_seconds: float
    started_at: str
    expires_at: str
    status: TimerStatus = TimerStatus.RUNNING
    remaining_seconds: Optional[float] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TriggerType(str, Enum):
    TIME = "time"
    INTERVAL = "interval"
    CRON = "cron"
    SYSTEM_EVENT = "system_event"
    APPLICATION_EVENT = "application_event"
    CUSTOM_CONDITION = "custom_condition"


class AutomationRule(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str = ""
    trigger_type: TriggerType = TriggerType.TIME
    cron_expression: Optional[str] = None
    enabled: bool = True
    trigger_config: dict[str, Any] = Field(default_factory=dict)
    condition_config: dict[str, Any] = Field(default_factory=dict)
    action_config: dict[str, Any] = Field(default_factory=dict)
    last_run_at: Optional[str] = None
    next_run_at: Optional[str] = None
    run_count: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
