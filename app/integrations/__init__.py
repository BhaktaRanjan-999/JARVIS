"""JARVIS Advanced Integrations Subsystem."""

from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.integrations.calendar import CalendarEvent, CalendarProvider
from app.integrations.chat import ChatMessageItem, ChatMessagingProvider
from app.integrations.companion import CompanionDeviceManager, PairedDevice
from app.integrations.email import EmailMessage, EmailProvider
from app.integrations.game_server import GameServerProvider, GameServerStatus
from app.integrations.github import GitHubIssue, GitHubPullRequest, GitHubProvider
from app.integrations.media import (
    MediaPlaybackState,
    MediaProvider,
    MediaTrack,
    SpotifyMusicProvider,
    WindowsMediaProvider,
)
from app.integrations.network import NetworkSecurityError, SafeNetworkClient
from app.integrations.smart_home import SmartDevice, SmartHomeProvider

__all__ = [
    "BaseIntegrationProvider",
    "CalendarEvent",
    "CalendarProvider",
    "ChatMessageItem",
    "ChatMessagingProvider",
    "CompanionDeviceManager",
    "EmailMessage",
    "EmailProvider",
    "GameServerProvider",
    "GameServerStatus",
    "GitHubIssue",
    "GitHubPullRequest",
    "GitHubProvider",
    "IntegrationStatus",
    "MediaPlaybackState",
    "MediaProvider",
    "MediaTrack",
    "NetworkSecurityError",
    "PairedDevice",
    "SafeNetworkClient",
    "SmartDevice",
    "SmartHomeProvider",
    "SpotifyMusicProvider",
    "WindowsMediaProvider",
]
