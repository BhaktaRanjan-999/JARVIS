"""MediaProvider interface definition."""

from abc import abstractmethod
from typing import Optional
from app.integrations.base import BaseIntegrationProvider
from app.integrations.media.models import MediaPlaybackState, MediaTrack


class MediaProvider(BaseIntegrationProvider):
    """Abstract interface for local or cloud media player controllers."""

    @property
    def service_type(self) -> str:
        return "media"

    @abstractmethod
    def play(self, query: Optional[str] = None) -> bool:
        """Start or resume playback, optionally querying a track or playlist."""
        pass

    @abstractmethod
    def pause(self) -> bool:
        """Pause current playback."""
        pass

    @abstractmethod
    def resume(self) -> bool:
        """Resume paused playback."""
        pass

    @abstractmethod
    def next_track(self) -> bool:
        """Skip to next track."""
        pass

    @abstractmethod
    def previous_track(self) -> bool:
        """Return to previous track."""
        pass

    @abstractmethod
    def get_current_track(self) -> Optional[MediaTrack]:
        """Retrieve metadata for currently playing track."""
        pass

    @abstractmethod
    def get_state(self) -> MediaPlaybackState:
        """Retrieve current playback state."""
        pass

    @abstractmethod
    def set_volume(self, volume_percent: int) -> bool:
        """Adjust playback volume from 0 to 100."""
        pass
