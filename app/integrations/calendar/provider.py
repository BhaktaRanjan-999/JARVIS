"""Calendar integration provider abstraction."""

from datetime import datetime, timezone
from typing import Any, Optional
from pydantic import BaseModel, Field
from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.logging import get_logger

logger = get_logger("integrations.calendar")


class CalendarEvent(BaseModel):
    id: str
    title: str
    start_time: str
    end_time: str
    location: Optional[str] = None
    description: Optional[str] = None


class CalendarProvider(BaseIntegrationProvider):
    """Provider-independent calendar integration service."""

    def __init__(self):
        self._events: dict[str, CalendarEvent] = {
            "evt_1": CalendarEvent(id="evt_1", title="Sprint Planning", start_time="2026-10-05T09:00:00Z", end_time="2026-10-05T10:00:00Z", location="Virtual / Discord"),
            "evt_2": CalendarEvent(id="evt_2", title="Code Review Session", start_time="2026-10-05T14:00:00Z", end_time="2026-10-05T15:00:00Z", location="Conference Room A"),
        }

    @property
    def name(self) -> str:
        return "calendar"

    @property
    def service_type(self) -> str:
        return "productivity"

    def is_available(self) -> bool:
        return True

    def get_status(self) -> IntegrationStatus:
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=True,
            details=f"Active events: {len(self._events)}",
        )

    def list_events(self) -> list[CalendarEvent]:
        return list(self._events.values())

    def search_events(self, query: str) -> list[CalendarEvent]:
        q = query.lower()
        return [e for e in self._events.values() if q in e.title.lower() or (e.description and q in e.description.lower())]

    def create_event(self, title: str, start_time: str, end_time: str, location: Optional[str] = None, description: Optional[str] = None) -> CalendarEvent:
        evt_id = f"evt_{len(self._events)+1}"
        event = CalendarEvent(id=evt_id, title=title, start_time=start_time, end_time=end_time, location=location, description=description)
        self._events[evt_id] = event
        logger.info(f"Created calendar event '{title}' ({evt_id})", event="calendar_event_created")
        return event

    def update_event(self, event_id: str, updates: dict[str, Any]) -> bool:
        if event_id not in self._events:
            return False
        curr = self._events[event_id].model_dump()
        curr.update(updates)
        self._events[event_id] = CalendarEvent.model_validate(curr)
        logger.info(f"Updated calendar event {event_id}", event="calendar_event_updated")
        return True

    def cancel_event(self, event_id: str) -> bool:
        if event_id in self._events:
            del self._events[event_id]
            logger.info(f"Cancelled calendar event {event_id}", event="calendar_event_cancelled")
            return True
        return False
