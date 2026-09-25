"""Unit tests for the application lifecycle manager."""

from app.core.lifecycle import ApplicationLifecycle, LifecycleState


def test_full_lifecycle_startup_and_shutdown(test_settings):
    """Verify complete startup sequence transitions and clean shutdown."""
    lifecycle = ApplicationLifecycle(test_settings)
    recorded_states = []

    lifecycle.register_state_listener(lambda state: recorded_states.append(state))

    # Initialize headless
    success = lifecycle.initialize(headless=True)
    assert success is True
    assert lifecycle.state == LifecycleState.READY

    # Verify state transitions occurred in correct sequence
    assert LifecycleState.CONFIGURING in recorded_states
    assert LifecycleState.DATABASE_INITIALIZED in recorded_states
    assert LifecycleState.SECURITY_INITIALIZED in recorded_states
    assert LifecycleState.SERVICES_INITIALIZED in recorded_states
    assert LifecycleState.READY in recorded_states

    # Verify container has initialized services
    assert lifecycle.container.db_manager is not None
    assert lifecycle.container.security_manager is not None
    assert lifecycle.container.tool_registry is not None
    assert lifecycle.container.ai_provider is not None
    assert len(lifecycle.container.tool_registry.list_tools()) >= 2

    # Pause listening
    lifecycle.pause_listening()
    assert lifecycle.state == LifecycleState.PAUSED

    # Resume listening
    lifecycle.resume_listening()
    assert lifecycle.state == LifecycleState.READY

    # Clean shutdown
    lifecycle.shutdown()
    assert lifecycle.state == LifecycleState.STOPPED
    assert recorded_states[-1] == LifecycleState.STOPPED


def test_lifecycle_database_failure_handling(test_settings, monkeypatch):
    """Verify lifecycle handles fatal database initialization errors gracefully."""
    import sqlite3

    def fail_init(*args, **kwargs):
        raise sqlite3.OperationalError("Simulated database corruption")

    monkeypatch.setattr("app.core.lifecycle.initialize_database_schema", fail_init)

    lifecycle = ApplicationLifecycle(test_settings)
    success = lifecycle.initialize(headless=True)

    assert success is False
    assert lifecycle.state == LifecycleState.ERROR
    assert "FAILED" in lifecycle.service_statuses.get("database", "")
