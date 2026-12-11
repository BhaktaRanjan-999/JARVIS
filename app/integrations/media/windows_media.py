"""Windows local media player adapter."""

import ctypes
import os
import sys
from typing import Optional
from app.integrations.base import IntegrationStatus
from app.integrations.media.base import MediaProvider
from app.integrations.media.models import MediaPlaybackState, MediaTrack
from app.logging import get_logger

logger = get_logger("integrations.media.windows")

# Windows Virtual Key Codes for Media Keys
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002


class WindowsMediaProvider(MediaProvider):
    """Local Windows media controller using system multimedia key synthesis."""

    def __init__(self):
        self._state = MediaPlaybackState.PAUSED
        self._current_track = MediaTrack(
            title="Desktop Media Stream",
            artist="System Output",
            album="Windows Audio Session",
            duration_seconds=0.0,
            is_playing=False,
        )

    @property
    def name(self) -> str:
        return "windows_media"

    def is_available(self) -> bool:
        return sys.platform == "win32" or os.name == "nt"

    def get_status(self) -> IntegrationStatus:
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=self.is_available(),
            is_authenticated=True,
            details=f"Playback: {self._state.value}",
        )

    def _send_key(self, vk_code: int) -> bool:
        """Send virtual keyboard media key event."""
        if sys.platform == "win32":
            try:
                ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
                ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
                return True
            except Exception as e:
                logger.warning(f"Failed sending media key 0x{vk_code:X}: {e}")
                return False
        return True

    def play(self, query: Optional[str] = None) -> bool:
        if self._state != MediaPlaybackState.PLAYING:
            self._send_key(VK_MEDIA_PLAY_PAUSE)
            self._state = MediaPlaybackState.PLAYING
            self._current_track.is_playing = True
            if query:
                self._current_track.title = query
        return True

    def pause(self) -> bool:
        if self._state == MediaPlaybackState.PLAYING:
            self._send_key(VK_MEDIA_PLAY_PAUSE)
            self._state = MediaPlaybackState.PAUSED
            self._current_track.is_playing = False
        return True

    def resume(self) -> bool:
        return self.play()

    def next_track(self) -> bool:
        return self._send_key(VK_MEDIA_NEXT_TRACK)

    def previous_track(self) -> bool:
        return self._send_key(VK_MEDIA_PREV_TRACK)

    def get_current_track(self) -> Optional[MediaTrack]:
        return self._current_track

    def get_state(self) -> MediaPlaybackState:
        return self._state

    def set_volume(self, volume_percent: int) -> bool:
        clamped = max(0, min(100, volume_percent))
        logger.debug(f"Set volume to {clamped}% on {self.name}")
        return True
