"""Unit tests for single-instance guard and inter-process activation."""

import time
import uuid
import pytest
from PySide6.QtCore import QCoreApplication

from app.core.single_instance import SingleInstanceManager


def test_single_instance_acquisition_and_secondary_detection():
    """Verify primary instance acquires lock and secondary instance detects it and sends SHOW."""
    test_app_id = f"jarvis_test_{uuid.uuid4().hex[:8]}"

    primary = SingleInstanceManager(app_id=test_app_id)
    secondary = SingleInstanceManager(app_id=test_app_id)

    # 1. Primary instance acquires lock
    assert primary.try_acquire() is True
    assert primary.is_primary is True

    # Track signal emission on primary
    signal_received = []
    primary.show_window_requested.connect(lambda: signal_received.append(True))

    # 2. Secondary instance attempts acquisition -> detects primary and sends SHOW
    assert secondary.try_acquire(timeout_ms=500) is False
    assert secondary.is_primary is False

    # Process events to allow primary to receive IPC message
    app = QCoreApplication.instance()
    for _ in range(10):
        app.processEvents()
        if signal_received:
            break
        time.sleep(0.05)

    assert len(signal_received) == 1

    # 3. Clean up primary
    primary.cleanup()
    secondary.cleanup()

    # 4. After cleanup, a new instance should be able to acquire
    third = SingleInstanceManager(app_id=test_app_id)
    assert third.try_acquire() is True
    assert third.is_primary is True
    third.cleanup()
