"""Quiet Hours policy engine managing Do-Not-Disturb periods and urgent overrides."""

from datetime import datetime, time
from typing import Optional
from app.notifications.models import NotificationLevel
from app.logging import get_logger

logger = get_logger("notifications.quiet_hours")


class QuietHoursPolicy:
    """Evaluates whether notifications should be silenced based on schedule and urgency."""

    def __init__(
        self,
        enabled: bool = False,
        start_time: str = "22:00",
        end_time: str = "07:00",
        urgent_override: bool = True,
    ):
        self.enabled = enabled
        self.start_time_str = start_time
        self.end_time_str = end_time
        self.urgent_override = urgent_override
        self._parsed_start: time = self._parse_time_str(start_time)
        self._parsed_end: time = self._parse_time_str(end_time)

    def set_schedule(self, start_time: str, end_time: str, enabled: Optional[bool] = None) -> None:
        self.start_time_str = start_time
        self.end_time_str = end_time
        self._parsed_start = self._parse_time_str(start_time)
        self._parsed_end = self._parse_time_str(end_time)
        if enabled is not None:
            self.enabled = enabled
        logger.info(
            f"Quiet hours updated: {self.start_time_str} to {self.end_time_str} (enabled={self.enabled})",
            event="quiet_hours_updated",
        )

    def is_in_quiet_hours(self, current_dt: Optional[datetime] = None) -> bool:
        """Check if given datetime (or now) falls inside the quiet hours window."""
        if not self.enabled:
            return False

        if current_dt is None:
            current_dt = datetime.now().astimezone()

        curr_time = current_dt.time()

        if self._parsed_start <= self._parsed_end:
            # Same day window, e.g. 13:00 to 17:00
            return self._parsed_start <= curr_time <= self._parsed_end
        else:
            # Overnight window, e.g. 22:00 to 07:00
            return curr_time >= self._parsed_start or curr_time <= self._parsed_end

    def can_deliver(self, level: NotificationLevel, current_dt: Optional[datetime] = None) -> bool:
        """Determines whether a notification with specified level can be delivered immediately."""
        if not self.is_in_quiet_hours(current_dt):
            return True

        # In quiet hours: allow urgent notification if urgent_override is active
        if level == NotificationLevel.URGENT and self.urgent_override:
            logger.info("Urgent notification overriding quiet hours", event="quiet_hours_override")
            return True

        return False

    def _parse_time_str(self, time_str: str) -> time:
        parts = time_str.strip().split(":")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        return time(hour=hour, minute=minute)
