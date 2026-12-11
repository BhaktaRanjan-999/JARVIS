"""Media integration interfaces and implementations."""

from app.integrations.media.base import MediaProvider
from app.integrations.media.models import MediaPlaybackState, MediaTrack
from app.integrations.media.spotify import SpotifyMusicProvider
from app.integrations.media.windows_media import WindowsMediaProvider

__all__ = [
    "MediaPlaybackState",
    "MediaProvider",
    "MediaTrack",
    "SpotifyMusicProvider",
    "WindowsMediaProvider",
]
