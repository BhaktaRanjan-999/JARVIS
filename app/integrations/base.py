"""Base interfaces and health contracts for external integrations."""

from abc import ABC, abstractmethod
from typing import Any, Optional
from pydantic import BaseModel, Field


class IntegrationStatus(BaseModel):
    """Normalized status and health for an external service integration."""
    name: str
    service_type: str
    is_available: bool = False
    is_authenticated: bool = False
    details: Optional[str] = None
    metrics: dict[str, Any] = Field(default_factory=dict)


class BaseIntegrationProvider(ABC):
    """Abstract base contract for an external service integration adapter."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier name for this provider."""
        pass

    @property
    @abstractmethod
    def service_type(self) -> str:
        """Category type (e.g. 'media', 'github', 'email', 'calendar')."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if provider dependencies and network connectivity are operational."""
        pass

    @abstractmethod
    def get_status(self) -> IntegrationStatus:
        """Return structured status and telemetry."""
        pass
