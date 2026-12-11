"""Timer Manager for background countdowns and expiration alerts."""

from datetime import datetime, timedelta, timezone
import threading
from typing import Any, Callable, List, Optional

from app.automation.models import Timer, TimerStatus
from app.database.repositories.timers import TimerRepository
from app.logging import get_logger
from app.notifications.models import NotificationChannel, NotificationLevel
from app.notifications.service import NotificationService

logger = get_logger("automation.timers")


class TimerManager:
    """Manages active timers, background countdowns, and expiration notifications."""

    def __init__(
        self,
        repository: TimerRepository,
        notification_service: Optional[NotificationService] = None,
        now_fn: Optional[Callable[[], datetime]] = None,
    ):
        self.repository = repository
        self.notification_service = notification_service
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._listeners: List[Callable[[Timer, str], None]] = []
        self._lock = threading.Lock()

    def set_notification_service(self, service: NotificationService) -> None:
        self.notification_service = service

    def add_listener(self, listener: Callable[[Timer, str], None]) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[Timer, str], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def start_timer(self, label: str, duration_seconds: float) -> Timer:
        """Create and start a new countdown timer."""
        now = self._now_fn()
        expires_at = now + timedelta(seconds=duration_seconds)
        now_str = now.isoformat()
        exp_str = expires_at.isoformat()

        timer_id = self.repository.create_timer(
            label=label.strip(),
            duration_seconds=duration_seconds,
            started_at=now_str,
            expires_at=exp_str,
            status=TimerStatus.RUNNING.value,
        )
        timer_dict = self.repository.get_timer(timer_id)
        timer = Timer(**timer_dict)
        logger.info(
            f"Timer started: '{timer.label}' for {timer.duration_seconds:.1f}s (Expires: {exp_str})",
            event="timer_started",
        )
        self._notify_listeners(timer, "started")
        return timer

    def get_timer(self, timer_id: str) -> Optional[Timer]:
        d = self.repository.get_timer(timer_id)
        if not d:
            return None
        timer = Timer(**d)
        # Update dynamic remaining seconds if running
        if timer.status == TimerStatus.RUNNING:
            try:
                exp_dt = datetime.fromisoformat(timer.expires_at)
                rem = max(0.0, (exp_dt - self._now_fn()).total_seconds())
                timer.remaining_seconds = rem
            except Exception:
                pass
        return timer

    def pause_timer(self, timer_id: str) -> Optional[Timer]:
        t = self.get_timer(timer_id)
        if not t or t.status != TimerStatus.RUNNING:
            return None

        exp_dt = datetime.fromisoformat(t.expires_at)
        rem = max(0.0, (exp_dt - self._now_fn()).total_seconds())
        self.repository.update_status(timer_id, TimerStatus.PAUSED.value, remaining_seconds=rem)
        updated = self.get_timer(timer_id)
        if updated:
            logger.info(f"Timer paused: '{updated.label}' ({rem:.1f}s remaining)", event="timer_paused")
            self._notify_listeners(updated, "paused")
        return updated

    def resume_timer(self, timer_id: str) -> Optional[Timer]:
        t = self.get_timer(timer_id)
        if not t or t.status != TimerStatus.PAUSED:
            return None

        rem = t.remaining_seconds or t.duration_seconds
        now = self._now_fn()
        new_exp = now + timedelta(seconds=rem)

        # Update expires_at and status in DB
        with self.repository.db_manager.transaction() as conn:
            conn.execute(
                "UPDATE timers SET status = 'running', expires_at = ?, remaining_seconds = ? WHERE id = ?;",
                (new_exp.isoformat(), rem, timer_id),
            )

        updated = self.get_timer(timer_id)
        if updated:
            logger.info(f"Timer resumed: '{updated.label}' ({rem:.1f}s remaining)", event="timer_resumed")
            self._notify_listeners(updated, "resumed")
        return updated

    def cancel_timer(self, timer_id: str) -> bool:
        t = self.get_timer(timer_id)
        if not t:
            return False
        ok = self.repository.update_status(timer_id, TimerStatus.CANCELLED.value)
        if ok and t:
            t.status = TimerStatus.CANCELLED
            logger.info(f"Timer cancelled: '{t.label}'", event="timer_cancelled")
            self._notify_listeners(t, "cancelled")
        return ok

    def list_active_timers(self) -> List[Timer]:
        raw = self.repository.list_timers(status=TimerStatus.RUNNING.value)
        timers = []
        for r in raw:
            t = Timer(**r)
            try:
                exp_dt = datetime.fromisoformat(t.expires_at)
                t.remaining_seconds = max(0.0, (exp_dt - self._now_fn()).total_seconds())
            except Exception:
                pass
            timers.append(t)
        return timers

    def check_expired_timers(self, current_dt: Optional[datetime] = None) -> List[Timer]:
        """Poll and expire any running timers whose deadline has arrived."""
        now = current_dt or self._now_fn()
        active = self.list_active_timers()

        expired = []
        for t in active:
            try:
                exp_dt = datetime.fromisoformat(t.expires_at)
                if exp_dt <= now:
                    self._expire_timer(t)
                    expired.append(t)
            except Exception as e:
                logger.error(f"Error checking timer {t.id}: {e}")

        return expired

    def _expire_timer(self, timer: Timer) -> None:
        self.repository.update_status(timer.id, TimerStatus.EXPIRED.value, remaining_seconds=0.0)
        timer.status = TimerStatus.EXPIRED
        timer.remaining_seconds = 0.0

        logger.info(f"Timer EXPIRED: '{timer.label}'", event="timer_expired")

        if self.notification_service:
            self.notification_service.notify(
                title="Timer Expired!",
                message=f"Timer '{timer.label}' ({timer.duration_seconds:.0f}s) has finished.",
                level=NotificationLevel.URGENT,
                channel=NotificationChannel.ALL,
                metadata={"timer_id": timer.id},
            )

        self._notify_listeners(timer, "expired")

    def _notify_listeners(self, timer: Timer, action: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(timer, action)
            except Exception as e:
                logger.error(f"Error in timer listener: {e}", event="listener_error")
