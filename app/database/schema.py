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


@migration(2, "Enhanced long-term memory schema with importance, source, active status, last_accessed, and metadata")
def migration_002_enhanced_memory(conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(memory);")
    columns = {row[1] for row in cursor.fetchall()}

    if "importance" not in columns:
        conn.execute("ALTER TABLE memory ADD COLUMN importance REAL DEFAULT 0.5;")
    if "source" not in columns:
        conn.execute("ALTER TABLE memory ADD COLUMN source TEXT DEFAULT 'explicit';")
    if "last_accessed_at" not in columns:
        conn.execute("ALTER TABLE memory ADD COLUMN last_accessed_at TEXT;")
    if "is_active" not in columns:
        conn.execute("ALTER TABLE memory ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;")
    if "metadata_json" not in columns:
        conn.execute("ALTER TABLE memory ADD COLUMN metadata_json TEXT DEFAULT '{}';")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_memory_active ON memory(is_active);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memory_importance ON memory(importance);")


@migration(3, "Comprehensive schema for tasks, reminders, automations, executions, notifications, and timers")
def migration_003_tasks_automations_notifications(conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()

    # 1. Enhance tasks table
    cursor.execute("PRAGMA table_info(tasks);")
    task_columns = {row[1] for row in cursor.fetchall()}
    if "description" not in task_columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN description TEXT DEFAULT '';")
    if "completion_date" not in task_columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN completion_date TEXT;")
    if "recurrence" not in task_columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN recurrence TEXT;")
    if "source" not in task_columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN source TEXT DEFAULT 'user';")
    if "metadata_json" not in task_columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN metadata_json TEXT DEFAULT '{}';")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date);")

    # 2. Reminders table
    conn.execute("""
    CREATE TABLE IF NOT EXISTS reminders (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        due_at TEXT NOT NULL,
        due_at_local TEXT NOT NULL,
        recurrence TEXT,
        status TEXT NOT NULL DEFAULT 'scheduled',
        notification_type TEXT NOT NULL DEFAULT 'both',
        snooze_count INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        metadata_json TEXT DEFAULT '{}'
    );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reminders_due_at ON reminders(due_at);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reminders_status ON reminders(status);")

    # 3. Enhance automations table
    cursor.execute("PRAGMA table_info(automations);")
    auto_columns = {row[1] for row in cursor.fetchall()}
    if "description" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN description TEXT DEFAULT '';")
    if "trigger_config_json" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN trigger_config_json TEXT DEFAULT '{}';")
    if "condition_config_json" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN condition_config_json TEXT DEFAULT '{}';")
    if "action_config_json" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN action_config_json TEXT DEFAULT '{}';")
    if "last_run_at" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN last_run_at TEXT;")
    if "next_run_at" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN next_run_at TEXT;")
    if "run_count" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN run_count INTEGER NOT NULL DEFAULT 0;")
    if "updated_at" not in auto_columns:
        conn.execute("ALTER TABLE automations ADD COLUMN updated_at TEXT;")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_automations_enabled ON automations(enabled);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_automations_next_run ON automations(next_run_at);")

    # 4. Automation executions audit log table
    conn.execute("""
    CREATE TABLE IF NOT EXISTS automation_executions (
        id TEXT PRIMARY KEY,
        automation_id TEXT NOT NULL,
        triggered_at TEXT NOT NULL,
        completed_at TEXT,
        status TEXT NOT NULL,
        action_result_json TEXT DEFAULT '{}',
        error TEXT,
        FOREIGN KEY(automation_id) REFERENCES automations(id) ON DELETE CASCADE
    );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_auto_exec_automation_id ON automation_executions(automation_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_auto_exec_triggered_at ON automation_executions(triggered_at);")

    # 5. Notifications table
    conn.execute("""
    CREATE TABLE IF NOT EXISTS notifications (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        level TEXT NOT NULL DEFAULT 'info',
        channel TEXT NOT NULL DEFAULT 'desktop',
        status TEXT NOT NULL DEFAULT 'pending',
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        delivered_at TEXT,
        metadata_json TEXT DEFAULT '{}'
    );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_status ON notifications(status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications(created_at);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_is_read ON notifications(is_read);")

    # 6. Timers table
    conn.execute("""
    CREATE TABLE IF NOT EXISTS timers (
        id TEXT PRIMARY KEY,
        label TEXT NOT NULL,
        duration_seconds REAL NOT NULL,
        started_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'running',
        remaining_seconds REAL,
        created_at TEXT NOT NULL,
        metadata_json TEXT DEFAULT '{}'
    );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_timers_status ON timers(status);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_timers_expires_at ON timers(expires_at);")


@migration(4, "Developer workspaces, code patches, and test execution runs")
def migration_004_developer_workspace(conn: sqlite3.Connection) -> None:
    # 1. Workspaces table
    conn.execute("""
    CREATE TABLE IF NOT EXISTS workspaces (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        root_path TEXT NOT NULL UNIQUE,
        project_type TEXT NOT NULL,
        allowed_paths_json TEXT DEFAULT '[]',
        config_json TEXT DEFAULT '{}',
        last_opened_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_workspaces_root_path ON workspaces(root_path);")

    # 2. Code patches table
    conn.execute("""
    CREATE TABLE IF NOT EXISTS code_patches (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        file_path TEXT NOT NULL,
        diff_content TEXT NOT NULL,
        backup_path TEXT,
        status TEXT NOT NULL DEFAULT 'preview',
        created_at TEXT NOT NULL,
        applied_at TEXT,
        FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_code_patches_workspace ON code_patches(workspace_id);")

    # 3. Test execution runs table
    conn.execute("""
    CREATE TABLE IF NOT EXISTS test_runs (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        command TEXT NOT NULL,
        exit_code INTEGER NOT NULL,
        passed_count INTEGER NOT NULL DEFAULT 0,
        failed_count INTEGER NOT NULL DEFAULT 0,
        error_count INTEGER NOT NULL DEFAULT 0,
        duration_seconds REAL NOT NULL DEFAULT 0.0,
        stdout TEXT DEFAULT '',
        stderr TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_test_runs_workspace ON test_runs(workspace_id);")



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
