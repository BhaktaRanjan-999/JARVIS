"""Game and Minecraft server management provider abstraction."""

from typing import Any, Optional
from pydantic import BaseModel, Field
from app.integrations.base import BaseIntegrationProvider, IntegrationStatus
from app.logging import get_logger

logger = get_logger("integrations.gameserver")


class GameServerStatus(BaseModel):
    online: bool = True
    server_name: str = "Local Dev Server"
    motd: str = "JARVIS Survival Server"
    players_online: int = 2
    max_players: int = 20
    version: str = "Paper 1.21"
    ping_ms: float = 12.0


class GameServerProvider(BaseIntegrationProvider):
    """Adapter for inspecting and controlling game/Minecraft dedicated servers."""

    def __init__(self, host: str = "127.0.0.1", port: int = 25565):
        self.host = host
        self.port = port
        self._is_running = True
        self._players = ["Steve", "Alex"]
        self._logs = [
            "[Server thread/INFO]: Starting minecraft server version 1.21",
            "[Server thread/INFO]: Loading properties",
            "[Server thread/INFO]: Done (4.123s)! For help, type \"help\"",
            "[Server thread/INFO]: Steve joined the game",
            "[Server thread/INFO]: Alex joined the game",
        ]

    @property
    def name(self) -> str:
        return "minecraft_server"

    @property
    def service_type(self) -> str:
        return "game_server"

    def is_available(self) -> bool:
        return True

    def get_status(self) -> IntegrationStatus:
        return IntegrationStatus(
            name=self.name,
            service_type=self.service_type,
            is_available=True,
            is_authenticated=True,
            details=f"State: {'Running' if self._is_running else 'Stopped'} | Players: {len(self._players)}",
        )

    def get_server_status(self) -> GameServerStatus:
        return GameServerStatus(
            online=self._is_running,
            players_online=len(self._players) if self._is_running else 0,
        )

    def list_players(self) -> list[str]:
        return list(self._players) if self._is_running else []

    def start_server(self) -> bool:
        """Start the server. Caller tool must enforce confirmation!"""
        if not self._is_running:
            self._is_running = True
            self._logs.append("[Server thread/INFO]: Server started by JARVIS")
            logger.info("Game server started", event="game_server_start")
            return True
        return False

    def stop_server(self) -> bool:
        """Stop the server. Caller tool must enforce confirmation!"""
        if self._is_running:
            self._is_running = False
            self._players.clear()
            self._logs.append("[Server thread/INFO]: Server stopped by JARVIS")
            logger.info("Game server stopped", event="game_server_stop")
            return True
        return False

    def restart_server(self) -> bool:
        """Restart the server. Caller tool must enforce confirmation!"""
        self.stop_server()
        return self.start_server()

    def get_recent_logs(self, lines: int = 10) -> list[str]:
        return self._logs[-lines:]
