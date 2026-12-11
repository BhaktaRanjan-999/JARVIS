"""SQLite database connection and lifecycle manager.

Configures connection pooling, WAL mode for high-concurrency Windows desktop use,
and transactional context management. Prepared for future migration to PostgreSQL.
"""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
import threading
from typing import Generator, Optional

from app.config.paths import resolve_data_path
from app.config.settings import DatabaseSettings
from app.logging import get_logger

logger = get_logger("database")


class DatabaseManager:
    """Manages SQLite connections, pragmas, and transactional scopes."""

    def __init__(self, settings: DatabaseSettings, base_dir: Optional[Path] = None):
        self.settings = settings
        if settings.path == ":memory:":
            self.db_path = ":memory:"
        else:
            resolved_path = resolve_data_path(settings.path, base_dir=base_dir)
            resolved_path.parent.mkdir(parents=True, exist_ok=True)
            self.db_path = str(resolved_path)

        self._local = threading.local()
        self._lock = threading.Lock()
        self._is_closed = False

    def get_connection(self) -> sqlite3.Connection:
        """Retrieve a thread-local SQLite connection initialized with required PRAGMAs."""
        if self._is_closed:
            raise RuntimeError("DatabaseManager has been closed.")

        if not hasattr(self._local, "conn") or self._local.conn is None:
            conn = sqlite3.connect(
                self.db_path,
                timeout=self.settings.timeout,
                check_same_thread=False,
            )
            conn.row_factory = sqlite3.Row

            # Apply performance & integrity pragmas
            with conn:
                if self.db_path != ":memory:" and self.settings.wal_mode:
                    conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA foreign_keys=ON;")
                conn.execute(f"PRAGMA busy_timeout={int(self.settings.timeout * 1000)};")

            self._local.conn = conn
            logger.debug(
                f"Opened new database connection for thread {threading.get_ident()}",
                event="connection_opened",
                path=self.db_path,
            )

        return self._local.conn

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager providing an atomic database transaction."""
        conn = self.get_connection()
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error("Transaction failed, rolled back", event="transaction_rollback", error=str(e))
            raise

    def close(self) -> None:
        """Close connections for the current thread and mark manager as closing."""
        with self._lock:
            self._is_closed = True
            if hasattr(self._local, "conn") and self._local.conn is not None:
                try:
                    self._local.conn.close()
                except Exception as e:
                    logger.warning("Error closing database connection", error=str(e))
                self._local.conn = None
            logger.info("Database manager closed", event="database_closed")
