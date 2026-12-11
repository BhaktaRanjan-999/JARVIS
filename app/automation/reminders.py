"""Reminder Manager handling scheduled reminders, duplicate prevention, snoozing, and recurrence."""

from datetime import datetime, timedelta, timezone
import threading
from typing import Any, Callable, List, Optional, Tuple

from app.automation.models import Reminder, ReminderStatus
from app.automation.time_parser import NaturalTimeParser, ParseResult
from app.database.repositories.reminders import ReminderRepository
from app.logging import get_logger
from app.notifications.models import NotificationChannel, NotificationLevel
from app.notifications.service import NotificationService

logger = get_logger("automation.reminders")


class ReminderManager:
    """Manages scheduled reminders, duplicate checks, triggering, and recurrence."""

    def __init__(
        self,
        repository: ReminderRepository,
        notification_service: Optional[NotificationService] = None,
        time_parser: Optional[NaturalTimeParser] = None,
    ):
        self.repository = repository
        self.notification_service = notification_service
        self.time_parser = time_parser or NaturalTimeParser()
        self._listeners: List[Callable[[Reminder, str], None]] = []
        self._lock = threading.Lock()

    def set_notification_service(self, service: NotificationService) -> None:
        self.notification_service = service

    def add_listener(self, listener: Callable[[Reminder, str], None]) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[Reminder, str], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def create_reminder_from_natural_language(
        self,
        command_text: str,
        notification_type: str = "both",
        reference_dt: Optional[datetime] = None,
    ) -> Tuple[Optional[Reminder], Optional[str]]:
        """Parse natural language command and create scheduled reminder.

        Returns (Reminder, None) on success or (None, clarification_prompt) if ambiguous.
        """
        parsed = self.time_parser.parse(command_text, reference_dt=reference_dt)
        if parsed.is_ambiguous:
            return None, parsed.clarification_prompt

        if not parsed.success or not parsed.target_datetime:
            return None, "I couldn't understand when you want to be reminded. Please specify a time or date."

        title = parsed.remaining_text if parsed.remaining_text else command_text.strip()
        return self.create_reminder(
            title=title,
            due_at_utc=parsed.target_iso_utc,
            due_at_local=parsed.target_display_local,
            recurrence=parsed.recurrence_rule,
            notification_type=notification_type,
        ), None

    def create_reminder(
        self,
        title: str,
        due_at_utc: str,
        due_at_local: str,
        recurrence: Optional[str] = None,
        notification_type: str = "both",
        metadata: Optional[dict[str, Any]] = None,
    ) -> Reminder:
        """Create and store a reminder with duplicate prevention."""
        title = title.strip()
        # Duplicate prevention: check if identical reminder due within 60s already scheduled
        active = self.list_reminders(status=ReminderStatus.SCHEDULED)
        for existing in active:
            if existing.title.lower() == title.lower():
                try:
                    t1 = datetime.fromisoformat(existing.due_at)
                    t2 = datetime.fromisoformat(due_at_utc)
                    if abs((t1 - t2).total_seconds()) < 60:
                        logger.warning(
                            f"Prevented duplicate reminder: '{title}' at {due_at_local}",
                            event="duplicate_reminder_prevented",
                        )
                        return existing
                except Exception:
                    pass

        rem_id = self.repository.create_reminder(
            title=title,
            due_at=due_at_utc,
            due_at_local=due_at_local,
            recurrence=recurrence,
            notification_type=notification_type,
            metadata=metadata,
        )
        rem_dict = self.repository.get_reminder(rem_id)
        reminder = Reminder(**rem_dict)
        logger.info(
            f"Reminder created: '{reminder.title}' due at {reminder.due_at_local} (recurrence={reminder.recurrence})",
            event="reminder_created",
        )
        self._notify_listeners(reminder, "created")
        return reminder

    def get_reminder(self, reminder_id: str) -> Optional[Reminder]:
        r = self.repository.get_reminder(reminder_id)
        return Reminder(**r) if r else None

    def snooze(self, reminder_id: str, minutes: int = 10) -> Optional[Reminder]:
        """Snooze reminder by specified minutes."""
        rem = self.get_reminder(reminder_id)
        if not rem:
            return None

        now = datetime.now().astimezone()
        new_dt = now + timedelta(minutes=minutes)
        new_due_utc = new_dt.astimezone(timezone.utc).isoformat()
        new_due_local = new_dt.strftime("%Y-%m-%d %I:%M %p")

        self.repository.snooze_reminder(reminder_id, new_due_utc, new_due_local)
        updated = self.get_reminder(reminder_id)
        if updated:
            logger.info(f"Reminder '{updated.title}' snoozed to {updated.due_at_local}", event="reminder_snoozed")
            self._notify_listeners(updated, "snoozed")
        return updated

    def dismiss(self, reminder_id: str) -> bool:
        rem = self.get_reminder(reminder_id)
        if not rem:
            return False
        ok = self.repository.update_status(reminder_id, ReminderStatus.DISMISSED.value)
        if ok and rem:
            rem.status = ReminderStatus.DISMISSED
            logger.info(f"Reminder '{rem.title}' dismissed", event="reminder_dismissed")
            self._notify_listeners(rem, "dismissed")
        return ok

    def cancel(self, reminder_id: str) -> bool:
        rem = self.get_reminder(reminder_id)
        if not rem:
            return False
        ok = self.repository.update_status(reminder_id, ReminderStatus.CANCELLED.value)
        if ok and rem:
            rem.status = ReminderStatus.CANCELLED
            logger.info(f"Reminder '{rem.title}' cancelled", event="reminder_cancelled")
            self._notify_listeners(rem, "cancelled")
        return ok

    def delete(self, reminder_id: str) -> bool:
        rem = self.get_reminder(reminder_id)
        ok = self.repository.delete_reminder(reminder_id)
        if ok and rem:
            self._notify_listeners(rem, "deleted")
        return ok

    def list_reminders(
        self,
        status: Optional[ReminderStatus] = None,
        due_before: Optional[str] = None,
        limit: int = 100,
    ) -> List[Reminder]:
        raw = self.repository.list_reminders(
            status=status.value if status else None,
            due_before=due_before,
            limit=limit,
        )
        return [Reminder(**r) for r in raw]

    def trigger_reminder(self, reminder: Reminder) -> None:
        """Deliver reminder notification and update or advance recurrence."""
        logger.info(f"Triggering reminder: '{reminder.title}'", event="reminder_triggered")

        channel = NotificationChannel.ALL
        if reminder.notification_type == "desktop":
            channel = NotificationChannel.DESKTOP
        elif reminder.notification_type == "voice":
            channel = NotificationChannel.VOICE

        if self.notification_service:
            self.notification_service.notify(
                title="Reminder",
                message=reminder.title,
                level=NotificationLevel.INFO,
                channel=channel,
                metadata={"reminder_id": reminder.id},
            )

        if reminder.recurrence:
            # Calculate next recurrence datetime
            next_dt = self._calculate_next_recurrence(reminder.recurrence)
            if next_dt:
                new_utc = next_dt.astimezone(timezone.utc).isoformat()
                new_local = next_dt.strftime("%Y-%m-%d %I:%M %p")
                self.repository.update_reminder(
                    reminder_id=reminder.id,
                    due_at=new_utc,
                    due_at_local=new_local,
                    status=ReminderStatus.SCHEDULED.value,
                )
                updated = self.get_reminder(reminder.id)
                if updated:
                    self._notify_listeners(updated, "rescheduled")
                return

        # Non-recurring: mark triggered
        self.repository.update_status(reminder.id, ReminderStatus.TRIGGERED.value)
        reminder.status = ReminderStatus.TRIGGERED
        self._notify_listeners(reminder, "triggered")

    def check_due_reminders(self, current_dt: Optional[datetime] = None) -> List[Reminder]:
        """Poll and trigger any reminders whose due time has arrived."""
        now = current_dt or datetime.now(timezone.utc)
        now_iso = now.isoformat()
        active = self.list_reminders(status=ReminderStatus.SCHEDULED, due_before=now_iso)

        triggered = []
        for r in active:
            self.trigger_reminder(r)
            triggered.append(r)
        return triggered

    def _calculate_next_recurrence(self, rule: str) -> Optional[datetime]:
        """Compute next run datetime based on recurrence rule."""
        now = datetime.now().astimezone()
        rule = rule.strip().lower()

        try:
            if rule.startswith("interval:"):
                # e.g. "interval:30m"
                m_str = rule.split(":")[1].replace("m", "")
                mins = int(m_str)
                return now + timedelta(minutes=mins)

            elif rule.startswith("daily:"):
                # e.g. "daily:08:00"
                parts = rule.split(":")[1:]
                h, m = int(parts[0]), int(parts[1])
                next_run = now.replace(hour=h, minute=m, second=0, microsecond=0)
                if next_run <= now:
                    next_run += timedelta(days=1)
                return next_run

            elif rule.startswith("weekday:"):
                # e.g. "weekday:09:00"
                parts = rule.split(":")[1:]
                h, m = int(parts[0]), int(parts[1])
                next_run = now.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=1)
                while next_run.weekday() >= 5:  # Skip Saturday/Sunday
                    next_run += timedelta(days=1)
                return next_run

            elif rule.startswith("weekly:"):
                # e.g. "weekly:mon:08:00"
                parts = rule.split(":")
                wname = parts[1]
                h, m = int(parts[2]), int(parts[3])
                day_map = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
                target_w = day_map.get(wname, 0)
                next_run = now.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=7)
                return next_run

        except Exception as e:
            logger.error(f"Error calculating next recurrence for rule '{rule}': {e}")

        return None

    def _notify_listeners(self, reminder: Reminder, action: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(reminder, action)
            except Exception as e:
                logger.error(f"Error in reminder listener: {e}", event="listener_error")
