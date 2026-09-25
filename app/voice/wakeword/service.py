"""Wake-word listener service placeholder.

[PLACEHOLDER] To be implemented in voice phase.
"""

from typing import Callable, Optional
from app.config.settings import WakeWordSettings
from app.logging import get_logger
from app.voice.base import BaseWakeWordService

logger = get_logger("voice.wakeword")


class PlaceholderWakeWordService(BaseWakeWordService):
    """Wake-word detector foundation placeholder."""

    def __init__(self, settings: WakeWordSettings):
        self.settings = settings
        self._listening = False
        self._callback: Optional[Callable[[], None]] = None

    def start(self, on_wake: Callable[[], None]) -> None:
        self._callback = on_wake
        self._listening = True
        logger.info(
            f"Wake-word service initialized (State: simulated standby, phrase='{self.settings.phrase}')",
            event="wakeword_started",
        )

    def stop(self) -> None:
        self._listening = False
        logger.info("Wake-word service stopped", event="wakeword_stopped")

    def is_listening(self) -> bool:
        return self._listening

    def simulate_wake(self) -> None:
        """Helper method for manual trigger or tests."""
        if self._listening and self._callback:
            logger.info("Wake-word triggered via simulation", event="wakeword_triggered")
            self._callback()
