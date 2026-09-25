"""Base repository pattern definition for persistence decoupling."""

from typing import Any
import sqlite3
from app.database.connection import DatabaseManager


class BaseRepository:
    """Base class for all SQLite database repositories."""

    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    @property
    def connection(self) -> sqlite3.Connection:
        return self.db_manager.get_connection()
