"""Media playback models and state enumerations."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class MediaPlaybackState(str, Enum):
    """Current state of media playback."""
    PLAYING = "PLAYING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"


class MediaTrack(BaseModel):
    """Metadata describing a media audio or video track."""
    title: str = Field(..., description="Track or song title")
    artist: str = Field(default="Unknown Artist", description="Performing artist or band")
    album: Optional[str] = Field(default=None, description="Album name")
    duration_seconds: float = Field(default=0.0, description="Duration of track in seconds")
    is_playing: bool = Field(default=False)
