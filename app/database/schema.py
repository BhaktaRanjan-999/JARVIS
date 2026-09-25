"""Database schema definition and migration runner for JARVIS SQLite persistence."""

from datetime import datetime, timezone
import sqlite3
from typing import Callable, List

from app.logging import get_logger

logger = get_logger("database.schema")

MIGRATIONS: List[tuple[int, str, Callable[[sqlite3.Connection], None]]] = []


def migration(version: int, description: str):
    """Decorator to register a schema migration."""
    def decorator(fn: Callable[[sqlite3.Connection], None]):
        MIGRATIONS.append((version, description, fn))
        return fn
    return decorator


@migration(1, "Initial core schema for conversations, memory, tasks, automations, settings, and audit logs")
def migration_001_initial_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    -- Conversations table
    CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        metadata_json TEXT DEFAULT '{}'
    );

    -- Messages table
    CREATE TABLE IF NOT EXISTS messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        tool_calls_json TEXT DEFAULT '[]',
        created_at TEXT NOT NULL,
        FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
    );

    CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at);

    -- Memory table
    CREATE TABLE IF NOT EXISTS memory (
        id TEXT PRIMARY KEY,
        key TEXT UNIQUE NOT NULL,
        value TEXT NOT NULL,
        category TEXT DEFAULT 'general',
        confidence REAL DEFAULT 1.0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_memory_key ON memory(key);
    CREATE INDEX IF NOT EXISTS idx_memory_category ON memory(category);

    -- Tasks table
    CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        priority INTEGER NOT NULL DEFAULT 1,
        due_date TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    -- Automations / Scheduled Jobs table
    CREATE TABLE IF NOT EXISTS automations (
        id TEXT PRIMARY KEY,
        name TEXT UNIQUE NOT NULL,
        trigger_type TEXT NOT NULL,
        cron_expression TEXT,
        enabled INTEGER NOT NULL DEFAULT 1,
        payload_json TEXT DEFAULT '{}',
        created_at TEXT NOT NULL
    );

    -- Settings key-value store table
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    -- Security Audit Logs table
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL,
        component TEXT NOT NULL,
        action TEXT NOT NULL,
        permission_level TEXT NOT NULL,
        status TEXT NOT NULL,
        details_json TEXT DEFAULT '{}'
    );

    CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs(timestamp);
    CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);
    """)


def initialize_database_schema(conn: sqlite3.Connection) -> None:
    """Run all unapplied migrations to ensure schema is at latest version."""
    with conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """)

        cursor = conn.cursor()
        cursor.execute("SELECT version FROM schema_migrations;")
        applied_versions = {row[0] for row in cursor.fetchall()}

        # Sort migrations by version ascending
        sorted_migrations = sorted(MIGRATIONS, key=lambda m: m[0])

        for version, desc, migration_fn in sorted_migrations:
            if version not in applied_versions:
                logger.info(f"Applying database migration v{version}: {desc}", event="migration_start")
                migration_fn(conn)
                now_str = datetime.now(timezone.utc).isoformat()
                conn.execute(
                    "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?);",
                    (version, desc, now_str),
                )
                logger.info(f"Successfully applied migration v{version}", event="migration_success")
