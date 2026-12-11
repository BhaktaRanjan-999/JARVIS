"""Spotify and cloud music service provider architecture."""

from typing import Optional
from app.integrations.base import IntegrationStatus
from app.integrations.media.base import MediaProvider
from app.integrations.media.models import MediaPlaybackState, MediaTrack
from app.logging import get_logger

logger = get_logger("integrations.media.spotify")


class SpotifyMusicProvider(MediaProvider):
    """Provider-independent music service adapter for Spotify."""

    def __init__(self, client_id: Optional[str] = None, client_secret: Optional[str] = None):
        self.client_id = client_id
        self.client_secret = client_secret
        self._state = MediaPlaybackState.PAUSED
        self._current_track = MediaTrack(
            title="Starboy",
            artist="The Weeknd",
            album="Starboy",
            duration_seconds=230.0,
            is_playing=False,
        )

    @property
    def name(self) -> str:
        return "spotify"

    def is_available(self) -> bool:
        # True if credentials configured or in simulated mode
        return True

    def get_status(self) -> IntegrationStatus:
        has_creds = bool(self.client_id and self.client_secret)
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=has_creds,
            details="Connected (Simulated/API Ready)" if has_creds else "Offline / Standby",
        )

    def play(self, query: Optional[str] = None) -> bool:
        self._state = MediaPlaybackState.PLAYING
        self._current_track.is_playing = True
        if query:
            self._current_track.title = query
        logger.info(f"Playing '{self._current_track.title}' via {self.name}", event="spotify_play")
        return True

    def pause(self) -> bool:
        self._state = MediaPlaybackState.PAUSED
        self._current_track.is_playing = False
        logger.info(f"Paused playback via {self.name}", event="spotify_pause")
        return True

    def resume(self) -> bool:
        return self.play()

    def next_track(self) -> bool:
        self._current_track = MediaTrack(
            title="Blinding Lights",
            artist="The Weeknd",
            album="After Hours",
            duration_seconds=200.0,
            is_playing=self._state == MediaPlaybackState.PLAYING,
        )
        return True

    def previous_track(self) -> bool:
        self._current_track = MediaTrack(
            title="Save Your Tears",
            artist="The Weeknd",
            album="After Hours",
            duration_seconds=215.0,
            is_playing=self._state == MediaPlaybackState.PLAYING,
        )
        return True

    def get_current_track(self) -> Optional[MediaTrack]:
        return self._current_track

    def get_state(self) -> MediaPlaybackState:
        return self._state

    def set_volume(self, volume_percent: int) -> bool:
        logger.debug(f"Adjusted {self.name} volume to {volume_percent}%")
        return True
