"""Notification Service orchestrating desktop toasts, voice alerts, quiet hours, and history."""

from datetime import datetime, timezone
import threading
from typing import Any, Callable, List, Optional

from app.database.repositories.notifications import NotificationRepository
from app.logging import get_logger
from app.notifications.models import NotificationChannel, NotificationItem, NotificationLevel, NotificationStatus
from app.notifications.quiet_hours import QuietHoursPolicy

logger = get_logger("notifications.service")


class NotificationService:
    """Central service managing notification dispatch, quiet hours filtering, and history."""

    def __init__(
        self,
        repository: NotificationRepository,
        quiet_hours: Optional[QuietHoursPolicy] = None,
        tray_manager: Optional[Any] = None,
        tts_provider: Optional[Any] = None,
    ):
        self.repository = repository
        self.quiet_hours = quiet_hours or QuietHoursPolicy(enabled=False)
        self.tray_manager = tray_manager
        self.tts_provider = tts_provider
        self._listeners: List[Callable[[NotificationItem], None]] = []
        self._lock = threading.Lock()
        self._queued_notifications: List[NotificationItem] = []

    def set_tray_manager(self, tray_manager: Any) -> None:
        self.tray_manager = tray_manager

    def set_tts_provider(self, tts_provider: Any) -> None:
        self.tts_provider = tts_provider

    def add_listener(self, listener: Callable[[NotificationItem], None]) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[NotificationItem], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def notify(
        self,
        title: str,
        message: str,
        level: NotificationLevel = NotificationLevel.INFO,
        channel: NotificationChannel = NotificationChannel.DESKTOP,
        metadata: Optional[dict[str, Any]] = None,
        check_quiet_hours: bool = True,
        current_dt: Optional[datetime] = None,
    ) -> NotificationItem:
        """Dispatch a notification across appropriate channels respecting quiet hours."""
        if isinstance(level, str):
            level = NotificationLevel(level)
        if isinstance(channel, str):
            channel = NotificationChannel(channel)

        # Check quiet hours policy
        can_deliver = True
        if check_quiet_hours and self.quiet_hours.enabled:
            can_deliver = self.quiet_hours.can_deliver(level, current_dt=current_dt)

        if not can_deliver:
            logger.info(
                f"Notification '{title}' held back by Quiet Hours policy",
                event="notification_queued",
                notif_level=level.value,
            )
            notif_id = self.repository.create_notification(
                title=title,
                message=message,
                level=level.value,
                channel=channel.value,
                status=NotificationStatus.QUIET_HOURS_QUEUED.value,
                metadata=metadata,
            )
            item = NotificationItem(
                id=notif_id,
                title=title,
                message=message,
                level=level,
                channel=channel,
                status=NotificationStatus.QUIET_HOURS_QUEUED,
                metadata=metadata or {},
            )
            with self._lock:
                self._queued_notifications.append(item)
            self._broadcast_to_listeners(item)
            return item

        # Delivered immediately
        notif_id = self.repository.create_notification(
            title=title,
            message=message,
            level=level.value,
            channel=channel.value,
            status=NotificationStatus.DELIVERED.value,
            metadata=metadata,
        )
        self.repository.mark_delivered(notif_id)

        now_str = datetime.now(timezone.utc).isoformat()
        item = NotificationItem(
            id=notif_id,
            title=title,
            message=message,
            level=level,
            channel=channel,
            status=NotificationStatus.DELIVERED,
            delivered_at=now_str,
            metadata=metadata or {},
        )

        logger.info(
            f"Delivering notification: [{level.value.upper()}] {title} - {message}",
            event="notification_dispatched",
            channel=channel.value,
        )

        # 1. Desktop Tray Toast
        if channel in (NotificationChannel.DESKTOP, NotificationChannel.ALL):
            self._dispatch_desktop(title, message, level)

        # 2. Voice Vocalization
        if channel in (NotificationChannel.VOICE, NotificationChannel.ALL):
            self._dispatch_voice(title, message, level)

        # 3. Broadcast to UI / Listeners
        self._broadcast_to_listeners(item)
        return item

    def _dispatch_desktop(self, title: str, message: str, level: NotificationLevel) -> None:
        try:
            if self.tray_manager and hasattr(self.tray_manager, "show_notification"):
                self.tray_manager.show_notification(
                    title=f"JARVIS: {title}",
                    message=message,
                )
            else:
                logger.debug(f"[Desktop Fallback] {title}: {message}")
        except Exception as e:
            logger.warning(f"Failed to display desktop toast: {e}", event="desktop_toast_error")

    def _dispatch_voice(self, title: str, message: str, level: NotificationLevel) -> None:
        try:
            if self.tts_provider and hasattr(self.tts_provider, "speak"):
                text_to_speak = f"{title}. {message}"
                # Run TTS in background worker to not block scheduler or main loop
                worker = threading.Thread(
                    target=self.tts_provider.speak,
                    args=(text_to_speak,),
                    daemon=True,
                    name="JARVIS-NotifTTS",
                )
                worker.start()
        except Exception as e:
            logger.warning(f"Failed to speak notification voice: {e}", event="voice_notif_error")

    def _broadcast_to_listeners(self, item: NotificationItem) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(item)
            except Exception as e:
                logger.error(f"Error in notification listener: {e}", event="listener_error")

    def flush_queued_notifications(self) -> list[NotificationItem]:
        """Deliver all notifications previously delayed by Quiet Hours."""
        with self._lock:
            queued = list(self._queued_notifications)
            self._queued_notifications.clear()

        delivered = []
        for item in queued:
            self.repository.update_status(item.id, NotificationStatus.DELIVERED.value)
            self.repository.mark_delivered(item.id)
            item.status = NotificationStatus.DELIVERED
            item.delivered_at = datetime.now(timezone.utc).isoformat()

            if item.channel in (NotificationChannel.DESKTOP, NotificationChannel.ALL):
                self._dispatch_desktop(item.title, item.message, item.level)
            if item.channel in (NotificationChannel.VOICE, NotificationChannel.ALL):
                self._dispatch_voice(item.title, item.message, item.level)

            self._broadcast_to_listeners(item)
            delivered.append(item)

        logger.info(f"Flushed {len(delivered)} queued notifications after Quiet Hours", event="quiet_hours_flushed")
        return delivered

    def get_history(self, limit: int = 50, unread_only: bool = False) -> list[dict[str, Any]]:
        return self.repository.list_notifications(unread_only=unread_only, limit=limit)

    def mark_as_read(self, notif_id: str) -> bool:
        return self.repository.mark_as_read(notif_id)

    def mark_all_as_read(self) -> int:
        return self.repository.mark_all_as_read()
