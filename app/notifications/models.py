"""Data models for notifications, priority levels, and delivery channels."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid
from pydantic import BaseModel, Field


class NotificationLevel(str, Enum):
    """Priority levels for notifications."""
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    URGENT = "urgent"


class NotificationChannel(str, Enum):
    """Delivery channels for notifications."""
    DESKTOP = "desktop"
    VOICE = "voice"
    UI = "ui"
    ALL = "all"


class NotificationStatus(str, Enum):
    """Delivery status of a notification."""
    PENDING = "pending"
    DELIVERED = "delivered"
    DISMISSED = "dismissed"
    QUIET_HOURS_QUEUED = "quiet_hours_queued"


class NotificationItem(BaseModel):
    """A notification dispatched or recorded in the system."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    message: str
    level: NotificationLevel = NotificationLevel.INFO
    channel: NotificationChannel = NotificationChannel.DESKTOP
    status: NotificationStatus = NotificationStatus.PENDING
    is_read: bool = False
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    delivered_at: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    sound: bool = True
