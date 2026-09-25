"""Configuration system for JARVIS using Pydantic Settings.

Supports loading from environment variables, .env file, and typed defaults.
Never stores or hardcodes secrets.
"""

from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseModel):
    """Core application lifecycle and metadata settings."""
    name: str = Field(default="JARVIS", description="Application display name")
    env: str = Field(default="development", description="Runtime environment: development | testing | production")
    debug: bool = Field(default=True, description="Enable debug mode")
    auto_start: bool = Field(default=False, description="Whether to launch on Windows startup")
    start_minimized: bool = Field(default=True, description="Whether to start minimized in system tray")


class LoggingSettings(BaseModel):
    """Structured logging configuration."""
    level: str = Field(default="INFO", description="Log level: DEBUG, INFO, WARNING, ERROR, CRITICAL")
    file_path: str = Field(default="data/logs/jarvis.log", description="Path to primary log file")
    json_format: bool = Field(default=False, description="Output structured JSON instead of text")
    console_output: bool = Field(default=True, description="Output logs to standard console")
    max_bytes: int = Field(default=10 * 1024 * 1024, description="Log file rotation max size in bytes (10MB)")
    backup_count: int = Field(default=5, description="Number of rotated log backups to keep")


class DatabaseSettings(BaseModel):
    """SQLite persistence settings with future PostgreSQL migration readiness."""
    path: str = Field(default="data/jarvis.db", description="Path to SQLite database file")
    wal_mode: bool = Field(default=True, description="Enable Write-Ahead Logging (WAL) for concurrency")
    timeout: float = Field(default=15.0, description="SQLite busy connection timeout in seconds")


class SecuritySettings(BaseModel):
    """Security, permission policies, and audit logging."""
    default_permission: str = Field(
        default="SAFE_EXECUTE",
        description="Default permission tier: READ | SAFE_EXECUTE | CONFIRM_REQUIRED | SENSITIVE | ADMIN",
    )
    require_confirmation: bool = Field(
        default=True,
        description="Require explicit user confirmation for CONFIRM_REQUIRED, SENSITIVE, or ADMIN actions",
    )
    audit_enabled: bool = Field(default=True, description="Record all tool calls and permission events in audit log")
    restricted_execution: bool = Field(
        default=True,
        description="Strictly restrict shell and OS-level commands by default",
    )


class AISettings(BaseModel):
    """Provider-agnostic AI model configuration."""
    provider: str = Field(
        default="mock",
        description="Active AI provider: openai | anthropic | gemini | local | mock",
    )
    model: str = Field(default="gpt-4o", description="Model identifier to use")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Model generation temperature")
    max_tokens: int = Field(default=2048, ge=1, le=128000, description="Maximum tokens per response")
    timeout_seconds: float = Field(default=30.0, description="Network timeout for AI requests")
    openai_api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    anthropic_api_key: Optional[str] = Field(default=None, description="Anthropic API key")
    gemini_api_key: Optional[str] = Field(default=None, description="Google Gemini API key")
    ollama_base_url: str = Field(default="http://localhost:11434", description="Local Ollama endpoint")


class VoiceSettings(BaseModel):
    """Voice synthesis and speech-to-text settings."""
    enabled: bool = Field(default=False, description="Enable voice interaction")
    stt_engine: str = Field(default="whisper", description="STT engine: whisper | system | mock")
    tts_engine: str = Field(default="system", description="TTS engine: pyttsx3 | edge_tts | system | mock")
    voice_name: str = Field(default="default", description="Voice profile name or index")
    rate: float = Field(default=1.0, ge=0.5, le=2.0, description="Speech rate multiplier")


class WakeWordSettings(BaseModel):
    """Wake-word detection configuration."""
    enabled: bool = Field(default=False, description="Enable background wake-word listening")
    phrase: str = Field(default="jarvis", description="Trigger phrase")
    engine: str = Field(default="mock", description="Wake-word engine: openwakeword | porcupine | mock")
    sensitivity: float = Field(default=0.6, ge=0.0, le=1.0, description="Detection sensitivity threshold")


class UISettings(BaseModel):
    """PySide6 graphical user interface and tray settings."""
    theme: str = Field(default="dark", description="UI theme: dark | light | system")
    always_on_top: bool = Field(default=False, description="Keep JARVIS window pinned on top")
    opacity: float = Field(default=0.98, ge=0.5, le=1.0, description="Window opacity")
    window_width: int = Field(default=950, description="Main window initial width in pixels")
    window_height: int = Field(default=680, description="Main window initial height in pixels")
    close_to_tray: bool = Field(default=True, description="Minimize window to system tray when closed")


class Settings(BaseSettings):
    """Root configuration object aggregating all subsystem settings."""

    app: AppSettings = Field(default_factory=AppSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    ai: AISettings = Field(default_factory=AISettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    wakeword: WakeWordSettings = Field(default_factory=WakeWordSettings)
    ui: UISettings = Field(default_factory=UISettings)

    model_config = SettingsConfigDict(
        env_prefix="JARVIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )
