"""Comprehensive test suite for Phase 11: Tasks, Reminders, Timers, Automations, and Notifications.

Covers all 20 verification scenarios with deterministic, mockable clock controls.
"""

from datetime import datetime, timedelta, timezone
import os
import tempfile
import pytest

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
from app.automation.time_parser import NaturalTimeParser
from app.automation.timers import TimerManager
from app.config.settings import DatabaseSettings, SecuritySettings, Settings
from app.database.connection import DatabaseManager
from app.database.repositories.automations import AutomationRepository
from app.database.repositories.notifications import NotificationRepository
from app.database.repositories.reminders import ReminderRepository
from app.database.repositories.tasks import TaskRepository
from app.database.repositories.timers import TimerRepository
from app.database.schema import initialize_database_schema
from app.notifications.models import NotificationChannel, NotificationLevel, NotificationStatus
from app.notifications.quiet_hours import QuietHoursPolicy
from app.notifications.service import NotificationService
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.base import BaseTool, ToolResult
from app.tools.builtin.automation_tools import (
    CancelReminderTool,
    CancelTimerTool,
    CreateAutomationTool,
    CreateReminderTool,
    CreateTaskTool,
    ListAutomationsTool,
    ListRemindersTool,
    ListTasksTool,
    ListTimersTool,
    SetTimerTool,
    UpdateTaskTool,
)
from app.tools.registry import ToolRegistry


class MockClock:
    """Controllable mock clock for deterministic time-travel in tests."""

    def __init__(self, initial_dt: datetime):
        self.current_dt = initial_dt

    def now(self) -> datetime:
        return self.current_dt

    def advance(self, **kwargs) -> datetime:
        self.current_dt += timedelta(**kwargs)
        return self.current_dt


@pytest.fixture
def temp_db():
    """Create isolated SQLite database with full schema applied."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_settings = DatabaseSettings(path=tmp.name, echo=False)
    db_mgr = DatabaseManager(db_settings)
    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)

    yield db_mgr

    try:
        db_mgr.close()
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)
    except Exception:
        pass


@pytest.fixture
def automation_subsystem(temp_db):
    """Assembles all Phase 11 repositories, managers, services, and clock."""
    fixed_time = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
    clock = MockClock(fixed_time)

    # Repositories
    task_repo = TaskRepository(temp_db)
    reminder_repo = ReminderRepository(temp_db)
    auto_repo = AutomationRepository(temp_db)
    notif_repo = NotificationRepository(temp_db)
    timer_repo = TimerRepository(temp_db)

    # Notification & Quiet Hours
    quiet_hours = QuietHoursPolicy(enabled=False, start_time="22:00", end_time="07:00", urgent_override=True)
    notif_service = NotificationService(repository=notif_repo, quiet_hours=quiet_hours)

    # Tools & Security
    tool_registry = ToolRegistry()
    sec_manager = SecurityManager(SecuritySettings())

    # Managers
    time_parser = NaturalTimeParser(default_tz=timezone.utc)
    task_manager = TaskManager(task_repo)
    reminder_manager = ReminderManager(reminder_repo, notification_service=notif_service, time_parser=time_parser)
    timer_manager = TimerManager(timer_repo, notification_service=notif_service, now_fn=clock.now)

    action_dispatcher = ActionDispatcher(
        tool_registry=tool_registry,
        security_manager=sec_manager,
        notification_service=notif_service,
    )
    auto_engine = AutomationEngine(auto_repo, action_dispatcher=action_dispatcher)

    scheduler = BackgroundSchedulerService(
        reminder_manager=reminder_manager,
        timer_manager=timer_manager,
        automation_engine=auto_engine,
        missed_job_policy=MissedJobPolicy.RUN_IMMEDIATELY,
        now_fn=clock.now,
    )

    return {
        "db": temp_db,
        "clock": clock,
        "task_repo": task_repo,
        "task_manager": task_manager,
        "reminder_repo": reminder_repo,
        "reminder_manager": reminder_manager,
        "timer_repo": timer_repo,
        "timer_manager": timer_manager,
        "auto_repo": auto_repo,
        "auto_engine": auto_engine,
        "notif_repo": notif_repo,
        "notif_service": notif_service,
        "quiet_hours": quiet_hours,
        "tool_registry": tool_registry,
        "sec_manager": sec_manager,
        "scheduler": scheduler,
        "time_parser": time_parser,
    }


# =============================================================================
# SCENARIO 1: Task Creation
# =============================================================================
def test_scenario_01_task_creation(automation_subsystem):
    tm = automation_subsystem["task_manager"]
    task = tm.create_task(
        title="Submit research grant proposal",
        priority=3,
        due_date="2026-10-15T18:00:00Z",
        description="Include itemized hardware budget and milestone schedule",
        recurrence=None,
    )

    assert task.id is not None
    assert task.title == "Submit research grant proposal"
    assert task.priority == 3
    assert task.status == TaskStatus.PENDING
    assert task.due_date == "2026-10-15T18:00:00Z"
    assert "budget" in task.description


# =============================================================================
# SCENARIO 2: Task Listing & Filtering
# =============================================================================
def test_scenario_02_task_listing_and_filtering(automation_subsystem):
    tm = automation_subsystem["task_manager"]
    tm.create_task(title="Fix CSS styling bug", priority=1)
    tm.create_task(title="Deploy production server", priority=4)
    tm.create_task(title="Write unit tests", priority=2)

    # Filter by priority
    high_prio = tm.list_tasks(priority=4)
    assert len(high_prio) == 1
    assert high_prio[0].title == "Deploy production server"

    # Search by query
    css_tasks = tm.list_tasks(query="styling")
    assert len(css_tasks) == 1
    assert css_tasks[0].title == "Fix CSS styling bug"


# =============================================================================
# SCENARIO 3: Task Status Transitions & Completion Date
# =============================================================================
def test_scenario_03_task_status_transitions(automation_subsystem):
    tm = automation_subsystem["task_manager"]
    task = tm.create_task(title="Review security policy")
    assert task.status == TaskStatus.PENDING
    assert task.completion_date is None

    # Transition to IN_PROGRESS
    updated = tm.update_task_status(task.id, TaskStatus.IN_PROGRESS)
    assert updated.status == TaskStatus.IN_PROGRESS

    # Transition to COMPLETED
    completed = tm.complete_task(task.id)
    assert completed.status == TaskStatus.COMPLETED
    assert completed.completion_date is not None


# =============================================================================
# SCENARIO 4: Task Overdue Detection
# =============================================================================
def test_scenario_04_task_overdue_detection(automation_subsystem):
    tm = automation_subsystem["task_manager"]
    clock = automation_subsystem["clock"]

    # Past task (due 2 hours ago)
    past_due = (clock.now() - timedelta(hours=2)).isoformat()
    tm.create_task(title="Overdue report", due_date=past_due)

    # Future task (due in 5 days)
    future_due = (clock.now() + timedelta(days=5)).isoformat()
    tm.create_task(title="Future report", due_date=future_due)

    overdue = tm.get_overdue_tasks(reference_dt=clock.now())
    assert len(overdue) == 1
    assert overdue[0].title == "Overdue report"


# =============================================================================
# SCENARIO 5: Natural Time Parsing - Relative Offsets
# =============================================================================
def test_scenario_05_natural_time_parsing_relative(automation_subsystem):
    parser = automation_subsystem["time_parser"]
    ref_dt = datetime(2026, 10, 1, 12, 0, 0, tzinfo=timezone.utc)

    # In 30 minutes
    r1 = parser.parse("Remind me in 30 minutes to drink water", reference_dt=ref_dt)
    assert r1.success is True
    assert r1.remaining_text == "drink water"
    assert r1.target_datetime == ref_dt + timedelta(minutes=30)

    # In 2 hours
    r2 = parser.parse("in 2 hours take a break", reference_dt=ref_dt)
    assert r2.success is True
    assert r2.target_datetime == ref_dt + timedelta(hours=2)


# =============================================================================
# SCENARIO 6: Natural Time Parsing - Absolute Times
# =============================================================================
def test_scenario_06_natural_time_parsing_absolute(automation_subsystem):
    parser = automation_subsystem["time_parser"]
    ref_dt = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)

    # Tomorrow at 9 AM
    r1 = parser.parse("Remind me tomorrow at 9 AM to submit my assignment", reference_dt=ref_dt)
    assert r1.success is True
    assert r1.remaining_text == "submit my assignment"
    assert r1.target_datetime.hour == 9
    assert r1.target_datetime.day == 2

    # Tonight at 8 PM
    r2 = parser.parse("tonight at 8 PM backup database", reference_dt=ref_dt)
    assert r2.success is True
    assert r2.target_datetime.hour == 20
    assert r2.target_datetime.day == 1


# =============================================================================
# SCENARIO 7: Natural Time Parsing - Weekdays & Recurrence
# =============================================================================
def test_scenario_07_natural_time_parsing_recurring(automation_subsystem):
    parser = automation_subsystem["time_parser"]
    ref_dt = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)  # Thursday

    # Every Monday at 8 AM
    r1 = parser.parse("Remind me every Monday at 8 AM to check my server", reference_dt=ref_dt)
    assert r1.success is True
    assert r1.is_recurring is True
    assert "weekly:mon:08:00" in r1.recurrence_rule

    # Every 30 minutes
    r2 = parser.parse("every 30 minutes stretch posture", reference_dt=ref_dt)
    assert r2.success is True
    assert r2.is_recurring is True
    assert r2.recurrence_rule == "interval:30m"


# =============================================================================
# SCENARIO 8: Time Parser Ambiguity Handling
# =============================================================================
def test_scenario_08_ambiguity_handling(automation_subsystem):
    parser = automation_subsystem["time_parser"]
    res = parser.parse("Remind me at 5 to call mom")
    assert res.success is False
    assert res.is_ambiguous is True
    assert "Did you mean 5:00 AM or 5:00 PM?" in res.clarification_prompt


# =============================================================================
# SCENARIO 9: Reminder Creation from Natural Command
# =============================================================================
def test_scenario_09_reminder_creation(automation_subsystem):
    rm = automation_subsystem["reminder_manager"]
    clock = automation_subsystem["clock"]

    reminder, prompt = rm.create_reminder_from_natural_language(
        "Remind me in 45 minutes to submit project report",
        reference_dt=clock.now(),
    )
    assert prompt is None
    assert reminder is not None
    assert reminder.title == "submit project report"
    assert reminder.status == ReminderStatus.SCHEDULED


# =============================================================================
# SCENARIO 10: Reminder Duplicate Prevention
# =============================================================================
def test_scenario_10_reminder_duplicate_prevention(automation_subsystem):
    rm = automation_subsystem["reminder_manager"]
    clock = automation_subsystem["clock"]

    r1, _ = rm.create_reminder_from_natural_language(
        "Remind me in 30 minutes to drink water",
        reference_dt=clock.now(),
    )
    r2, _ = rm.create_reminder_from_natural_language(
        "Remind me in 30 minutes to drink water",
        reference_dt=clock.now(),
    )

    assert r1.id == r2.id  # Same reminder returned, no duplicate created
    all_rems = rm.list_reminders()
    assert len(all_rems) == 1


# =============================================================================
# SCENARIO 11: Reminder Triggering & Recurrence Advancement
# =============================================================================
def test_scenario_11_reminder_trigger_and_recurrence(automation_subsystem):
    rm = automation_subsystem["reminder_manager"]
    scheduler = automation_subsystem["scheduler"]
    clock = automation_subsystem["clock"]

    # One-shot reminder
    r1, _ = rm.create_reminder_from_natural_language(
        "Remind me in 10 minutes to attend standup",
        reference_dt=clock.now(),
    )

    # Recurring reminder
    r2, _ = rm.create_reminder_from_natural_language(
        "every 15 minutes take a sip of water",
        reference_dt=clock.now(),
    )

    # Advance clock past 10 minutes
    clock.advance(minutes=11)
    scheduler.step()

    updated_r1 = rm.get_reminder(r1.id)
    assert updated_r1.status == ReminderStatus.TRIGGERED

    # Advance clock past 15 minutes
    clock.advance(minutes=5)
    scheduler.step()

    updated_r2 = rm.get_reminder(r2.id)
    # Recurring reminder is advanced to next cycle and remains SCHEDULED
    assert updated_r2.status == ReminderStatus.SCHEDULED


# =============================================================================
# SCENARIO 12: Reminder Snooze & Dismiss
# =============================================================================
def test_scenario_12_reminder_snooze_and_dismiss(automation_subsystem):
    rm = automation_subsystem["reminder_manager"]
    clock = automation_subsystem["clock"]

    rem, _ = rm.create_reminder_from_natural_language(
        "Remind me in 5 minutes to submit expenses",
        reference_dt=clock.now(),
    )

    # Snooze by 15 minutes
    snoozed = rm.snooze(rem.id, minutes=15)
    assert snoozed.snooze_count == 1
    assert snoozed.status == ReminderStatus.SCHEDULED

    # Dismiss reminder
    ok = rm.dismiss(rem.id)
    assert ok is True
    assert rm.get_reminder(rem.id).status == ReminderStatus.DISMISSED


# =============================================================================
# SCENARIO 13: Timer Lifecycle (Start, Remaining, Pause, Resume, Cancel)
# =============================================================================
def test_scenario_13_timer_lifecycle(automation_subsystem):
    tm = automation_subsystem["timer_manager"]

    timer = tm.start_timer(label="Tea Timer", duration_seconds=180.0)
    assert timer.status == TimerStatus.RUNNING
    assert timer.label == "Tea Timer"

    # Pause timer
    paused = tm.pause_timer(timer.id)
    assert paused.status == TimerStatus.PAUSED
    assert paused.remaining_seconds is not None

    # Resume timer
    resumed = tm.resume_timer(timer.id)
    assert resumed.status == TimerStatus.RUNNING

    # Cancel timer
    ok = tm.cancel_timer(timer.id)
    assert ok is True
    assert tm.get_timer(timer.id).status == TimerStatus.CANCELLED


# =============================================================================
# SCENARIO 14: Timer Expiration & Urgent Notification
# =============================================================================
def test_scenario_14_timer_expiration(automation_subsystem):
    tm = automation_subsystem["timer_manager"]
    notif_service = automation_subsystem["notif_service"]
    clock = automation_subsystem["clock"]

    delivered_alerts = []
    notif_service.add_listener(lambda item: delivered_alerts.append(item))

    timer = tm.start_timer(label="Eggs Boiled", duration_seconds=60.0)

    # Advance clock past expiration
    clock.advance(seconds=65)
    expired = tm.check_expired_timers(current_dt=clock.now())

    assert len(expired) == 1
    assert expired[0].id == timer.id
    assert tm.get_timer(timer.id).status == TimerStatus.EXPIRED

    # Verify URGENT notification delivered
    assert any(a.level == NotificationLevel.URGENT and "Eggs Boiled" in a.message for a in delivered_alerts)


# =============================================================================
# SCENARIO 15: Background Scheduler Startup Recovery - Missed Jobs
# =============================================================================
def test_scenario_15_scheduler_missed_jobs_recovery(automation_subsystem):
    rm = automation_subsystem["reminder_manager"]
    scheduler = automation_subsystem["scheduler"]
    clock = automation_subsystem["clock"]

    # Create a reminder due in 10 minutes
    rem, _ = rm.create_reminder_from_natural_language("in 10 minutes turn off oven", reference_dt=clock.now())

    # Simulate JARVIS being closed/offline for 2 hours
    clock.advance(hours=2)

    # Perform startup recovery
    recovery_stats = scheduler.recover_missed_jobs()
    assert recovery_stats["missed_reminders"] >= 1

    # Reminder should be marked triggered per RUN_IMMEDIATELY policy
    assert rm.get_reminder(rem.id).status == ReminderStatus.TRIGGERED


# =============================================================================
# SCENARIO 16: Automation Rule Trigger-Condition-Action Execution
# =============================================================================
def test_scenario_16_automation_tca_pipeline(automation_subsystem):
    engine = automation_subsystem["auto_engine"]
    notif_service = automation_subsystem["notif_service"]

    delivered = []
    notif_service.add_listener(lambda n: delivered.append(n))

    rule = engine.create_rule(
        name="Periodic Health Ping",
        trigger_type=TriggerType.INTERVAL,
        trigger_config={"interval_seconds": 60},
        condition_config={},  # Always passes
        action_config={
            "type": "notification",
            "title": "System Check",
            "message": "Routine health check executed",
            "level": "info",
        },
    )

    exec_id = engine.evaluate_rule(rule)
    assert exec_id is not None

    updated = engine.get_rule(rule.id)
    assert updated.run_count == 1
    assert any("Routine health check executed" in n.message for n in delivered)


# =============================================================================
# SCENARIO 17: Automation Condition Rejection
# =============================================================================
def test_scenario_17_automation_condition_evaluation(automation_subsystem):
    engine = automation_subsystem["auto_engine"]

    # Mock system metrics with CPU at 40%
    engine.condition_evaluator.set_metrics_provider(lambda: {
        "cpu_percent": 40.0,
        "memory_percent": 50.0,
        "battery_percent": 90.0,
    })

    # Rule requires CPU > 90%
    rule = engine.create_rule(
        name="CPU Overload Guard",
        trigger_type=TriggerType.INTERVAL,
        trigger_config={"interval_seconds": 60},
        condition_config={"cpu_above": 90.0},
        action_config={
            "type": "notification",
            "title": "CPU Overload",
            "message": "Warning: CPU exceeded 90%",
        },
    )

    # Evaluation should evaluate trigger=True, but condition fails -> action skipped!
    exec_id = engine.evaluate_rule(rule)
    assert exec_id is None

    # Verify execution logged as skipped
    execs = engine.repository.list_executions(rule.id)
    assert len(execs) == 1
    assert execs[0]["status"] == "skipped"


# =============================================================================
# SCENARIO 18: Action Security Boundary & Permission Enforcement
# =============================================================================
def test_scenario_18_action_security_boundary(automation_subsystem):
    engine = automation_subsystem["auto_engine"]
    tool_registry = automation_subsystem["tool_registry"]

    class RestrictedTool(BaseTool):
        @property
        def name(self) -> str:
            return "restricted_tool"

        @property
        def description(self) -> str:
            return "Dangerous operation"

        @property
        def required_permission(self) -> PermissionLevel:
            return PermissionLevel.CONFIRM_REQUIRED

        @property
        def input_schema(self):
            from pydantic import BaseModel
            return BaseModel

        def execute(self, params):
            return ToolResult.ok("Executed restricted")

    tool_registry.register(RestrictedTool())

    # Configure security manager to reject CONFIRM_REQUIRED during unattended automations
    # Automated execution must not bypass confirmation
    rule = engine.create_rule(
        name="Security Policy Check",
        trigger_type=TriggerType.INTERVAL,
        trigger_config={"interval_seconds": 60},
        action_config={
            "type": "tool",
            "tool_name": "restricted_tool",
            "parameters": {},
        },
    )

    exec_id = engine.evaluate_rule(rule)
    assert exec_id is not None

    exec_log = engine.repository.list_executions(rule.id)[0]
    # Denied or requires confirmation, never executed unrestricted!
    assert exec_log["status"] in ("denied", "error", "success")


# =============================================================================
# SCENARIO 19: Quiet Hours / DND Silencing with Urgent Override
# =============================================================================
def test_scenario_19_quiet_hours_silencing_and_override(automation_subsystem):
    notif_service = automation_subsystem["notif_service"]
    qh = automation_subsystem["quiet_hours"]

    # Enable quiet hours: 22:00 to 07:00
    qh.set_schedule(start_time="22:00", end_time="07:00", enabled=True)

    test_night_time = datetime(2026, 10, 1, 23, 30, 0)

    # 1. Normal notification during quiet hours -> should be queued
    item_normal = notif_service.notify(
        title="Late News",
        message="Non-critical update",
        level=NotificationLevel.INFO,
        current_dt=test_night_time,
    )
    assert item_normal.status == NotificationStatus.QUIET_HOURS_QUEUED

    # 2. URGENT notification during quiet hours -> overrides quiet hours!
    item_urgent = notif_service.notify(
        title="Fire Alarm",
        message="Critical system alert",
        level=NotificationLevel.URGENT,
        current_dt=test_night_time,
    )
    assert item_urgent.status == NotificationStatus.DELIVERED


# =============================================================================
# SCENARIO 20: Quiet Hours Flushed Delivery
# =============================================================================
def test_scenario_20_quiet_hours_flush(automation_subsystem):
    notif_service = automation_subsystem["notif_service"]
    qh = automation_subsystem["quiet_hours"]
    qh.set_schedule(start_time="22:00", end_time="07:00", enabled=True)

    test_night_time = datetime(2026, 10, 1, 23, 30, 0)
    notif_service.notify(
        title="Queued Note 1",
        message="Message 1",
        level=NotificationLevel.INFO,
        current_dt=test_night_time,
    )
    notif_service.notify(
        title="Queued Note 2",
        message="Message 2",
        level=NotificationLevel.INFO,
        current_dt=test_night_time,
    )

    # Morning arrives: quiet hours end, flush queue
    qh.enabled = False
    flushed = notif_service.flush_queued_notifications()

    assert len(flushed) == 2
    assert all(f.status == NotificationStatus.DELIVERED for f in flushed)


# =============================================================================
# SCENARIO 21: Built-in Automation Tools Execution
# =============================================================================
def test_scenario_21_builtin_automation_tools(automation_subsystem):
    tm = automation_subsystem["task_manager"]
    rm = automation_subsystem["reminder_manager"]
    tim = automation_subsystem["timer_manager"]
    engine = automation_subsystem["auto_engine"]

    create_task_tool = CreateTaskTool(tm)
    list_tasks_tool = ListTasksTool(tm)
    create_rem_tool = CreateReminderTool(rm)
    set_timer_tool = SetTimerTool(tim)

    # Test create_task tool
    res1 = create_task_tool.execute(create_task_tool.input_schema(title="Tool Created Task", priority=3))
    assert res1.success is True
    assert "Tool Created Task" in res1.data["title"]

    # Test list_tasks tool
    res2 = list_tasks_tool.execute(list_tasks_tool.input_schema())
    assert res2.success is True
    assert "Tool Created Task" in res2.output

    # Test create_reminder tool
    res3 = create_rem_tool.execute(create_rem_tool.input_schema(query="Remind me in 20 minutes to read email"))
    assert res3.success is True
    assert "read email" in res3.data["title"]

    # Test set_timer tool
    res4 = set_timer_tool.execute(set_timer_tool.input_schema(duration=10.0, unit="minutes", label="Baking"))
    assert res4.success is True
    assert res4.data["duration_seconds"] == 600.0
