"""Single instance manager preventing multiple JARVIS processes from running.

Uses Qt QLocalServer / QLocalSocket IPC to detect running instances and
bring the primary window to the foreground when a second instance is launched.
"""

import getpass
from typing import Optional
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from app.logging import get_logger

logger = get_logger("core.single_instance")


class SingleInstanceManager(QObject):
    """Enforces a single running instance of JARVIS per Windows user session."""

    show_window_requested = Signal()

    def __init__(self, app_id: str = "jarvis_single_instance", parent: Optional[QObject] = None):
        super().__init__(parent)
        username = getpass.getuser()
        self.server_name = f"{app_id}_{username}"
        self.server: Optional[QLocalServer] = None
        self._is_primary: bool = False

    @property
    def is_primary(self) -> bool:
        """True if this process successfully acquired the single-instance lock."""
        return self._is_primary

    def try_acquire(self, timeout_ms: int = 500) -> bool:
        """Attempt to acquire the single-instance lock.

        Returns True if this is the primary instance.
        If another instance is already running, notifies it to show its window and returns False.
        """
        # Test if an existing server is listening
        test_socket = QLocalSocket(self)
        test_socket.connectToServer(self.server_name)

        if test_socket.waitForConnected(timeout_ms):
            logger.info("Existing JARVIS instance detected. Requesting it to show window.", event="instance_secondary")
            test_socket.write(b"SHOW\n")
            test_socket.flush()
            test_socket.waitForBytesWritten(timeout_ms)
            self._client_socket = test_socket
            self._is_primary = False
            return False

        # Clean up any stale server socket from a previous crashed process
        QLocalServer.removeServer(self.server_name)

        # Start primary listening server
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._handle_incoming_connection)

        if not self.server.listen(self.server_name):
            logger.warning(
                f"Failed to start single-instance IPC server on '{self.server_name}': {self.server.errorString()}",
                event="ipc_server_failed",
            )
            # Proceed as primary despite server failure
            self._is_primary = True
            return True

        self._is_primary = True
        logger.info(f"Single-instance IPC server active on '{self.server_name}'", event="instance_primary")
        return True

    def _handle_incoming_connection(self) -> None:
        """Process incoming command from a newly launched second instance."""
        if not self.server:
            return

        client_socket = self.server.nextPendingConnection()
        if not client_socket:
            return

        if client_socket.bytesAvailable() == 0:
            client_socket.waitForReadyRead(300)

        data = bytes(client_socket.readAll()).decode("utf-8", errors="ignore").strip()
        logger.info(f"Received IPC message from second instance: '{data}'", event="ipc_message_received")
        if "SHOW" in data:
            self.show_window_requested.emit()

        client_socket.disconnectFromServer()
        client_socket.deleteLater()

    def cleanup(self) -> None:
        """Close IPC server and remove server name registration."""
        if self.server:
            try:
                self.server.close()
            except Exception:
                pass
            QLocalServer.removeServer(self.server_name)
            self.server = None
            logger.debug("Closed single-instance IPC server.", event="ipc_server_closed")
