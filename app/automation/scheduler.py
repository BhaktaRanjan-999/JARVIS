"""Background Scheduler Service managing persistent job queues, recovery, and timers."""

from datetime import datetime, timedelta, timezone
from enum import Enum
import threading
import time
from typing import Any, Callable, List, Optional

from app.automation.engine import AutomationEngine
from app.automation.models import Reminder, ReminderStatus, Timer, TimerStatus
from app.automation.reminders import ReminderManager
from app.automation.timers import TimerManager
from app.logging import get_logger

logger = get_logger("automation.scheduler")


class MissedJobPolicy(str, Enum):
    RUN_IMMEDIATELY = "run_immediately"
    SKIP = "skip"
    RESCHEDULE = "reschedule"


class BackgroundSchedulerService:
    """Persistent background scheduler running independent of the main UI window."""

    def __init__(
        self,
        reminder_manager: ReminderManager,
        timer_manager: TimerManager,
        automation_engine: Optional[AutomationEngine] = None,
        missed_job_policy: MissedJobPolicy = MissedJobPolicy.RUN_IMMEDIATELY,
        poll_interval_seconds: float = 1.0,
        now_fn: Optional[Callable[[], datetime]] = None,
    ):
        self.reminder_manager = reminder_manager
        self.timer_manager = timer_manager
        self.automation_engine = automation_engine
        self.missed_job_policy = missed_job_policy
        self.poll_interval = poll_interval_seconds
        self._now_fn = now_fn

        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def get_now(self) -> datetime:
        if self._now_fn:
            return self._now_fn()
        return datetime.now(timezone.utc)

    def set_now_fn(self, now_fn: Optional[Callable[[], datetime]]) -> None:
        self._now_fn = now_fn

    @property
    def is_running(self) -> bool:
        return self._worker_thread is not None and self._worker_thread.is_alive()

    def start(self) -> None:
        """Start the background scheduler thread."""
        with self._lock:
            if self.is_running:
                logger.warning("Background scheduler already running.")
                return

            self._stop_event.clear()
            # Perform startup recovery before starting background loop
            self.recover_missed_jobs()

            self._worker_thread = threading.Thread(
                target=self._run_loop,
                name="JARVIS-Scheduler",
                daemon=True,
            )
            self._worker_thread.start()
            logger.info("Background scheduler started.", event="scheduler_started")

    def stop(self, timeout: float = 2.0) -> None:
        """Signal background scheduler to stop and wait for completion."""
        with self._lock:
            if not self.is_running:
                return

            self._stop_event.set()

        if self._worker_thread:
            self._worker_thread.join(timeout=timeout)
            logger.info("Background scheduler stopped.", event="scheduler_stopped")

    def recover_missed_jobs(self) -> dict[str, int]:
        """Detect and process jobs that expired or became due while the app was offline."""
        now = self.get_now()
        now_iso = now.isoformat()
        recovered_stats = {"missed_reminders": 0, "rescheduled_reminders": 0, "expired_timers": 0}

        # 1. Recover missed reminders
        active_reminders = self.reminder_manager.list_reminders(
            status=ReminderStatus.SCHEDULED,
            due_before=now_iso,
        )

        for rem in active_reminders:
            try:
                due_dt = datetime.fromisoformat(rem.due_at)
                if due_dt.tzinfo is None:
                    due_dt = due_dt.replace(tzinfo=timezone.utc)

                elapsed_seconds = (now - due_dt).total_seconds()
                logger.warning(
                    f"Detected missed reminder: '{rem.title}' (was due at {rem.due_at_local}, elapsed: {elapsed_seconds:.0f}s)",
                    event="missed_reminder_detected",
                )

                if self.missed_job_policy == MissedJobPolicy.RUN_IMMEDIATELY:
                    # Notify with note that it was missed
                    if self.reminder_manager.notification_service:
                        from app.notifications.models import NotificationLevel
                        self.reminder_manager.notification_service.notify(
                            title="Missed Reminder",
                            message=f"{rem.title} (Originally due at {rem.due_at_local})",
                            level=NotificationLevel.WARNING,
                        )
                    if rem.recurrence:
                        next_dt = self.reminder_manager._calculate_next_recurrence(rem.recurrence)
                        if next_dt:
                            self.reminder_manager.repository.update_reminder(
                                reminder_id=rem.id,
                                due_at=next_dt.astimezone(timezone.utc).isoformat(),
                                due_at_local=next_dt.strftime("%Y-%m-%d %I:%M %p"),
                                status=ReminderStatus.SCHEDULED.value,
                            )
                            recovered_stats["rescheduled_reminders"] += 1
                    else:
                        self.reminder_manager.repository.update_status(rem.id, ReminderStatus.TRIGGERED.value)
                        recovered_stats["missed_reminders"] += 1

                elif self.missed_job_policy == MissedJobPolicy.SKIP:
                    self.reminder_manager.repository.update_status(rem.id, ReminderStatus.DISMISSED.value)
                    recovered_stats["missed_reminders"] += 1

                elif self.missed_job_policy == MissedJobPolicy.RESCHEDULE:
                    if rem.recurrence:
                        next_dt = self.reminder_manager._calculate_next_recurrence(rem.recurrence)
                        if next_dt:
                            self.reminder_manager.repository.update_reminder(
                                reminder_id=rem.id,
                                due_at=next_dt.astimezone(timezone.utc).isoformat(),
                                due_at_local=next_dt.strftime("%Y-%m-%d %I:%M %p"),
                                status=ReminderStatus.SCHEDULED.value,
                            )
                            recovered_stats["rescheduled_reminders"] += 1
                    else:
                        self.reminder_manager.repository.update_status(rem.id, ReminderStatus.DISMISSED.value)

            except Exception as e:
                logger.error(f"Error recovering reminder {rem.id}: {e}")

        # 2. Recover expired timers
        running_timers = self.timer_manager.list_active_timers()
        for t in running_timers:
            try:
                exp_dt = datetime.fromisoformat(t.expires_at)
                if exp_dt <= now:
                    self.timer_manager._expire_timer(t)
                    recovered_stats["expired_timers"] += 1
            except Exception as e:
                logger.error(f"Error recovering timer {t.id}: {e}")

        logger.info(f"Startup recovery completed: {recovered_stats}", event="recovery_complete")
        return recovered_stats

    def step(self, current_dt: Optional[datetime] = None) -> None:
        """Execute a single polling tick. Can be called manually for fast deterministic tests."""
        now = current_dt or self.get_now()

        # 1. Timers
        self.timer_manager.check_expired_timers(current_dt=now)

        # 2. Reminders
        self.reminder_manager.check_due_reminders(current_dt=now)

        # 3. Automations
        if self.automation_engine:
            self.automation_engine.evaluate_active_rules(current_dt=now)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.step()
            except Exception as e:
                logger.error(f"Unexpected error in scheduler loop: {e}", exc_info=True)

            self._stop_event.wait(self.poll_interval)
