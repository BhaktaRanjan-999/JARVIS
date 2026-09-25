"""Unit tests for configuration loading and validation."""

import os
import pytest
from pydantic import ValidationError
from app.config.settings import Settings, AISettings, VoiceSettings
from app.config.loader import ensure_application_directories, get_settings, reset_settings


def test_default_settings():
    """Verify default configuration has expected production defaults."""
    settings = Settings()
    assert settings.app.name == "JARVIS"
    assert settings.app.env == "development"
    assert settings.logging.level == "INFO"
    assert settings.database.path == "data/jarvis.db"
    assert settings.database.wal_mode is True
    assert settings.security.default_permission == "SAFE_EXECUTE"
    assert settings.security.require_confirmation is True
    assert settings.ai.provider == "mock"
    assert settings.ui.theme == "dark"


def test_environment_variable_override(monkeypatch):
    """Verify environment variables correctly override defaults."""
    monkeypatch.setenv("JARVIS_APP__NAME", "JARVIS-TEST")
    monkeypatch.setenv("JARVIS_APP__DEBUG", "false")
    monkeypatch.setenv("JARVIS_AI__PROVIDER", "openai")
    monkeypatch.setenv("JARVIS_AI__TEMPERATURE", "0.2")

    settings = Settings()
    assert settings.app.name == "JARVIS-TEST"
    assert settings.app.debug is False
    assert settings.ai.provider == "openai"
    assert settings.ai.temperature == 0.2


def test_validation_constraints():
    """Verify numeric boundaries and validation errors."""
    with pytest.raises(ValidationError):
        AISettings(temperature=3.5)  # Max is 2.0

    with pytest.raises(ValidationError):
        VoiceSettings(rate=0.1)  # Min is 0.5


def test_ensure_application_directories(temp_dir):
    """Verify directories are auto-created."""
    settings = Settings()
    ensure_application_directories(settings, base_dir=temp_dir)
    assert (temp_dir / "data").exists()
    assert (temp_dir / "data" / "logs").exists()
