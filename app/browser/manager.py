"""Central BrowserManager orchestrating sessions, backend engines, and crash recovery."""

import threading
from typing import Optional
from app.browser.backends import BaseBrowserBackend, create_browser_backend
from app.browser.session import BrowserSession
from app.config.settings import BrowserSettings
from app.logging import get_logger

logger = get_logger("browser.manager")


class BrowserManager:
    """Manages browser instance lifecycle, active session pooling, and crash recovery."""

    def __init__(self, settings: Optional[BrowserSettings] = None, backend: Optional[BaseBrowserBackend] = None):
        self.settings = settings or BrowserSettings()
        self._backend = backend or create_browser_backend(self.settings)
        self._active_session: Optional[BrowserSession] = None
        self._sessions: dict[str, BrowserSession] = {}
        self._lock = threading.Lock()

    @property
    def backend(self) -> BaseBrowserBackend:
        return self._backend

    def set_backend(self, backend: BaseBrowserBackend) -> None:
        """Inject a specific backend (useful for testing or fallback)."""
        with self._lock:
            if self._active_session:
                self.close_all()
            self._backend = backend

    def get_or_create_session(self, force_new: bool = False) -> BrowserSession:
        """Retrieve existing active session or instantiate a new one."""
        with self._lock:
            if not force_new and self._active_session and self._active_session.is_active:
                return self._active_session

            # Start backend if not running, with fallback to MockBrowserBackend
            try:
                self._backend.start()
            except Exception as e:
                logger.warning(
                    f"Failed starting browser backend ({e}). Falling back to MockBrowserBackend.",
                    event="backend_start_fallback",
                )
                from app.browser.backends.mock_backend import MockBrowserBackend
                self._backend = MockBrowserBackend()
                self._backend.start()

            session = BrowserSession(self._backend)
            self._active_session = session
            self._sessions[session.session_id] = session
            logger.info(
                f"Started new browser session {session.session_id} using {self._backend.name}",
                event="session_created",
                session_id=session.session_id,
            )
            return session

    def get_active_session(self) -> Optional[BrowserSession]:
        """Return the current active session if one exists and is open."""
        with self._lock:
            if self._active_session and self._active_session.is_active:
                return self._active_session
            return None

    def close_session(self, session_id: Optional[str] = None) -> None:
        """Close specified session or current active session."""
        with self._lock:
            sid = session_id or (self._active_session.session_id if self._active_session else None)
            if not sid:
                return

            session = self._sessions.pop(sid, None)
            if session:
                session.close()

            if self._active_session and self._active_session.session_id == sid:
                self._active_session = None

            # If no sessions remain, stop the underlying browser to conserve resources
            if not self._sessions:
                try:
                    self._backend.stop()
                except Exception as e:
                    logger.debug(f"Error stopping backend on session close: {e}")

    def close_all(self) -> None:
        """Close all open sessions and terminate browser engine."""
        with self._lock:
            for s in list(self._sessions.values()):
                try:
                    s.close()
                except Exception:
                    pass
            self._sessions.clear()
            self._active_session = None
            try:
                self._backend.stop()
            except Exception as e:
                logger.debug(f"Error terminating browser: {e}")
            logger.info("All browser sessions closed and browser engine terminated.", event="browser_all_closed")

    def recover_from_crash(self) -> BrowserSession:
        """Handle browser crashes by restarting the backend and creating a fresh session."""
        with self._lock:
            logger.warning("Attempting crash recovery for browser engine...", event="browser_crash_recovery")
            try:
                self._backend.stop()
            except Exception:
                pass

            self._active_session = None
            self._sessions.clear()

            self._backend.start()
            new_session = BrowserSession(self._backend)
            self._active_session = new_session
            self._sessions[new_session.session_id] = new_session
            logger.info("Browser engine recovered successfully.", event="browser_recovery_success")
            return new_session
