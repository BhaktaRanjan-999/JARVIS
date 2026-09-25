"""Unit tests for SQLite database manager, schema migrations, and repositories."""

import sqlite3
from app.database.connection import DatabaseManager
from app.database.schema import initialize_database_schema
from app.config.settings import DatabaseSettings


def test_database_connection_and_pragmas(temp_dir):
    """Verify database initialization and SQLite pragmas."""
    db_file = temp_dir / "pragma_test.db"
    mgr = DatabaseManager(DatabaseSettings(path=str(db_file), wal_mode=False, timeout=5.0))
    conn = mgr.get_connection()

    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys;")
    assert cursor.fetchone()[0] == 1

    mgr.close()


def test_schema_migrations_idempotency(db_manager):
    """Verify running migrations twice does not raise errors."""
    with db_manager.transaction() as conn:
        initialize_database_schema(conn)

    # Check migration table
    cursor = db_manager.get_connection().cursor()
    cursor.execute("SELECT COUNT(*) FROM schema_migrations;")
    assert cursor.fetchone()[0] >= 1


def test_conversation_and_message_repository(repos):
    """Verify conversation and message persistence operations."""
    conv_repo = repos["conversations"]

    # Create conversation
    conv_id = conv_repo.create_conversation("System Setup", metadata={"source": "test"})
    assert conv_id is not None

    conv = conv_repo.get_conversation(conv_id)
    assert conv["title"] == "System Setup"
    assert conv["metadata"]["source"] == "test"

    # Add messages
    msg_id1 = conv_repo.add_message(conv_id, "user", "Hello JARVIS")
    msg_id2 = conv_repo.add_message(conv_id, "assistant", "Greetings, sir.", tool_calls=[{"name": "system_info"}])

    assert msg_id1 is not None
    assert msg_id2 is not None

    messages = conv_repo.get_messages(conv_id)
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Hello JARVIS"
    assert messages[1]["tool_calls"][0]["name"] == "system_info"

    # List conversations
    all_convs = conv_repo.list_conversations()
    assert any(c["id"] == conv_id for c in all_convs)

    # Delete conversation (cascades to messages)
    assert conv_repo.delete_conversation(conv_id) is True
    assert conv_repo.get_conversation(conv_id) is None
    assert len(conv_repo.get_messages(conv_id)) == 0


def test_audit_repository(repos):
    """Verify audit log entries and filtering."""
    audit_repo = repos["audit"]

    log_id1 = audit_repo.log_audit(
        component="tools",
        action="execute:system_info",
        permission_level="READ",
        status="APPROVED",
        details={"ip": "127.0.0.1"},
    )
    log_id2 = audit_repo.log_audit(
        component="security",
        action="execute:rmdir",
        permission_level="ADMIN",
        status="DENIED_ADMIN_BLOCKED",
    )

    assert log_id1 > 0
    assert log_id2 > log_id1

    all_logs = audit_repo.list_audit_logs()
    assert len(all_logs) >= 2

    tool_logs = audit_repo.list_audit_logs(component="tools")
    assert any(l["action"] == "execute:system_info" for l in tool_logs)

    denied_logs = audit_repo.list_audit_logs(status="DENIED_ADMIN_BLOCKED")
    assert len(denied_logs) == 1
    assert denied_logs[0]["action"] == "execute:rmdir"


def test_memory_repository(repos):
    """Verify key-value memory upsert and query."""
    mem_repo = repos["memory"]

    mem_repo.set_memory("user_preference_editor", "vscode", category="prefs")
    mem_repo.set_memory("user_name", "Tony", category="profile")

    entry = mem_repo.get_memory("user_preference_editor")
    assert entry is not None
    assert entry["value"] == "vscode"

    # Upsert with new value
    mem_repo.set_memory("user_preference_editor", "neovim", category="prefs")
    updated_entry = mem_repo.get_memory("user_preference_editor")
    assert updated_entry["value"] == "neovim"

    # Filter by category
    prefs = mem_repo.list_memories(category="prefs")
    assert len(prefs) == 1
    assert prefs[0]["value"] == "neovim"


def test_settings_repository(repos):
    """Verify dynamic settings repository."""
    settings_repo = repos["settings"]

    settings_repo.set_setting("volume", 80)
    assert settings_repo.get_setting("volume") == 80
    assert settings_repo.get_setting("non_existent", "default_val") == "default_val"


def test_task_repository(repos):
    """Verify task lifecycle persistence."""
    task_repo = repos["tasks"]

    t_id = task_repo.create_task("Clean temp files", priority=2)
    tasks = task_repo.list_tasks(status="pending")
    assert any(t["id"] == t_id for t in tasks)

    task_repo.update_task_status(t_id, "completed")
    completed = task_repo.list_tasks(status="completed")
    assert any(t["id"] == t_id for t in completed)
