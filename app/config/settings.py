"""Configuration system for JARVIS using Pydantic Settings.

Supports loading from environment variables, .env file, and typed defaults.
Never stores or hardcodes secrets.
"""

from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseModel):
    """Core application lifecycle and metadata settings."""
    name: str = Field(default="JARVIS", description="Application display name")
    env: str = Field(default="development", description="Runtime environment: development | testing | production")
    debug: bool = Field(default=True, description="Enable debug mode")
    auto_start: bool = Field(default=False, description="Whether to launch on Windows startup")
    start_minimized: bool = Field(default=False, description="Whether to start minimized in system tray")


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
        description="Active AI provider: openai | anthropic | gemini | ollama | local | mock",
    )
    model: str = Field(default="gpt-4o", description="Model identifier to use")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Model generation temperature")
    max_tokens: int = Field(default=2048, ge=1, le=128000, description="Maximum tokens per response")
    max_context_tokens: int = Field(default=4096, ge=512, le=1000000, description="Maximum context window tokens")
    timeout_seconds: float = Field(default=30.0, description="Network timeout for AI requests (TIMEOUT_SECONDS)")
    request_timeout: float = Field(default=30.0, description="Alias for timeout_seconds (REQUEST_TIMEOUT)")
    retry_count: int = Field(default=3, ge=0, le=10, description="Retry attempts for transient failures (RETRY_COUNT)")
    max_retries: int = Field(default=3, ge=0, le=10, description="Alias for retry_count (MAX_RETRIES)")
    streaming: bool = Field(default=False, description="Enable streaming responses if provider supports it (STREAMING)")
    streaming_enabled: bool = Field(default=False, description="Alias for streaming (STREAMING_ENABLED)")
    api_endpoint: Optional[str] = Field(default=None, description="Custom API endpoint or base URL (API_ENDPOINT)")
    api_base_url: Optional[str] = Field(default=None, description="Alias for api_endpoint (API_BASE_URL)")
    api_key: Optional[str] = Field(default=None, description="Primary AI provider API key (API_KEY)")
    openai_api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    anthropic_api_key: Optional[str] = Field(default=None, description="Anthropic API key")
    gemini_api_key: Optional[str] = Field(default=None, description="Google Gemini API key")
    ollama_base_url: str = Field(default="http://localhost:11434", description="Local Ollama endpoint")

    # Personality and System Prompt Configuration
    assistant_name: str = Field(default="JARVIS", description="Display and spoken assistant name")
    personality: str = Field(
        default="Professional, calm, helpful, concise, and slightly conversational.",
        description="Core personality traits for the assistant",
    )
    response_style: str = Field(default="concise", description="Response style: concise | detailed | technical")
    conciseness: str = Field(default="high", description="Conciseness setting: high | medium | low")
    system_prompt: Optional[str] = Field(default=None, description="Custom base system prompt override")

    @model_validator(mode="after")
    def sync_ai_aliases(self) -> "AISettings":
        # Sync timeout aliases
        if self.request_timeout != 30.0 and self.timeout_seconds == 30.0:
            self.timeout_seconds = self.request_timeout
        elif self.timeout_seconds != 30.0 and self.request_timeout == 30.0:
            self.request_timeout = self.timeout_seconds

        # Sync retry aliases
        if self.max_retries != 3 and self.retry_count == 3:
            self.retry_count = self.max_retries
        elif self.retry_count != 3 and self.max_retries == 3:
            self.max_retries = self.retry_count

        # Sync streaming aliases
        if self.streaming_enabled and not self.streaming:
            self.streaming = True
        elif self.streaming and not self.streaming_enabled:
            self.streaming_enabled = True

        # Sync endpoint aliases
        if self.api_base_url and not self.api_endpoint:
            self.api_endpoint = self.api_base_url
        elif self.api_endpoint and not self.api_base_url:
            self.api_base_url = self.api_endpoint

        # Generic api_key fallbacks
        if self.api_key:
            if self.provider == "openai" and not self.openai_api_key:
                self.openai_api_key = self.api_key
            elif self.provider == "anthropic" and not self.anthropic_api_key:
                self.anthropic_api_key = self.api_key
            elif self.provider == "gemini" and not self.gemini_api_key:
                self.gemini_api_key = self.api_key

        return self


class VoiceSettings(BaseModel):
    """Voice synthesis and speech-to-text settings."""
    enabled: bool = Field(default=False, description="Enable voice interaction (VOICE_ENABLED)")
    stt_provider: str = Field(default="mock", description="STT provider: system | google | mock (STT_PROVIDER)")
    stt_engine: str = Field(default="mock", description="Legacy alias for stt_provider")
    stt_language: str = Field(default="en-US", description="Language code for speech recognition (STT_LANGUAGE)")
    language: str = Field(default="en-US", description="Legacy alias for stt_language")
    tts_provider: str = Field(default="mock", description="TTS provider: sapi | system | mock (TTS_PROVIDER)")
    tts_engine: str = Field(default="mock", description="Legacy alias for tts_provider")
    tts_voice: str = Field(default="default", description="Voice profile name or index (TTS_VOICE)")
    voice_name: str = Field(default="default", description="Legacy alias for tts_voice")
    tts_speed: float = Field(default=1.0, ge=0.5, le=2.0, description="Speech rate multiplier (TTS_SPEED)")
    rate: float = Field(default=1.0, ge=0.5, le=2.0, description="Legacy alias for tts_speed")
    tts_volume: float = Field(default=1.0, ge=0.0, le=1.0, description="TTS output volume (TTS_VOLUME)")
    volume: float = Field(default=1.0, ge=0.0, le=1.0, description="Legacy alias for tts_volume")
    microphone_device: Optional[str] = Field(default=None, description="Preferred audio capture device name (MICROPHONE_DEVICE)")
    input_device: Optional[str] = Field(default=None, description="Legacy alias for microphone_device")
    audio_output_device: Optional[str] = Field(default=None, description="Preferred audio output device name (AUDIO_OUTPUT_DEVICE)")
    output_device: Optional[str] = Field(default=None, description="Legacy alias for audio_output_device")
    record_conversations: bool = Field(default=False, description="Persist audio recordings (Privacy: disabled by default)")

    @model_validator(mode="after")
    def sync_aliases(self) -> "VoiceSettings":
        if self.stt_provider != self.stt_engine:
            if self.stt_engine != "mock" and self.stt_provider == "mock":
                self.stt_provider = self.stt_engine
            else:
                self.stt_engine = self.stt_provider

        if self.stt_language != "en-US" and self.language == "en-US":
            self.language = self.stt_language
        elif self.language != "en-US" and self.stt_language == "en-US":
            self.stt_language = self.language

        if self.tts_provider != self.tts_engine:
            if self.tts_engine != "mock" and self.tts_provider == "mock":
                self.tts_provider = self.tts_engine
            else:
                self.tts_engine = self.tts_provider

        if self.tts_voice != "default" and self.voice_name == "default":
            self.voice_name = self.tts_voice
        elif self.voice_name != "default" and self.tts_voice == "default":
            self.tts_voice = self.voice_name

        if self.tts_speed != 1.0 and self.rate == 1.0:
            self.rate = self.tts_speed
        elif self.rate != 1.0 and self.tts_speed == 1.0:
            self.tts_speed = self.rate

        if self.tts_volume != 1.0 and self.volume == 1.0:
            self.volume = self.tts_volume
        elif self.volume != 1.0 and self.tts_volume == 1.0:
            self.tts_volume = self.volume

        if self.microphone_device and not self.input_device:
            self.input_device = self.microphone_device
        elif self.input_device and not self.microphone_device:
            self.microphone_device = self.input_device

        if self.audio_output_device and not self.output_device:
            self.output_device = self.audio_output_device
        elif self.output_device and not self.audio_output_device:
            self.audio_output_device = self.output_device

        return self


class WakeWordSettings(BaseModel):
    """Wake-word detection configuration."""
    enabled: bool = Field(default=False, description="Enable background wake-word listening (WAKE_WORD_ENABLED)")
    phrase: str = Field(default="Hey JARVIS", description="Default trigger phrase (WAKE_WORD)")
    wake_word: str = Field(default="Hey JARVIS", description="Alias for trigger phrase (WAKE_WORD)")
    provider: str = Field(default="mock", description="Wake-word provider: system | lightweight | mock")
    engine: str = Field(default="mock", description="Legacy alias for provider")
    sensitivity: float = Field(default=0.6, ge=0.0, le=1.0, description="Detection sensitivity threshold")
    microphone: Optional[str] = Field(default=None, description="Specific microphone for wake-word listener (MICROPHONE_DEVICE)")

    @model_validator(mode="after")
    def sync_wakeword_aliases(self) -> "WakeWordSettings":
        if self.wake_word != "Hey JARVIS" and self.phrase == "Hey JARVIS":
            self.phrase = self.wake_word
        elif self.phrase != "Hey JARVIS" and self.wake_word == "Hey JARVIS":
            self.wake_word = self.phrase

        if self.provider != self.engine:
            if self.engine != "mock" and self.provider == "mock":
                self.provider = self.engine
            else:
                self.engine = self.provider

        return self


class UISettings(BaseModel):
    """PySide6 graphical user interface and tray settings."""
    theme: str = Field(default="dark", description="UI theme: dark | light | system")
    always_on_top: bool = Field(default=False, description="Keep JARVIS window pinned on top")
    opacity: float = Field(default=0.98, ge=0.5, le=1.0, description="Window opacity")
    window_width: int = Field(default=950, description="Main window initial width in pixels")
    window_height: int = Field(default=680, description="Main window initial height in pixels")
    close_to_tray: bool = Field(default=True, description="Minimize window to system tray when closed")


class BrowserSettings(BaseModel):
    """Browser automation and web intelligence settings."""
    browser_type: str = Field(default="chromium", description="Browser engine: chromium | firefox | webkit")
    headless: bool = Field(default=True, description="Run browser in background headless mode")
    default_timeout_ms: int = Field(default=30000, description="Default action timeout in milliseconds")
    page_load_timeout_ms: int = Field(default=30000, description="Page navigation load timeout in milliseconds")
    download_dir: str = Field(default="data/downloads", description="Directory to store downloaded files safely")
    max_page_text_length: int = Field(default=12000, description="Maximum characters of extracted webpage body")
    max_links_extracted: int = Field(default=30, description="Maximum number of links extracted from a page")
    max_search_results: int = Field(default=10, description="Maximum number of search results returned")
    search_provider: str = Field(default="duckduckgo", description="Search provider: duckduckgo | searxng | mock")
    user_agent: Optional[str] = Field(default=None, description="Custom HTTP User-Agent string")
    allow_downloads: bool = Field(default=True, description="Enable controlled downloads")


class MemorySettings(BaseModel):
    """Long-term memory, personalization, and retention settings."""
    enabled: bool = Field(default=True, description="Enable long-term memory retrieval and persistence")
    auto_extract_enabled: bool = Field(default=True, description="Automatically extract potential memories from conversations")
    auto_extract: Optional[bool] = Field(default=None, description="Alias for auto_extract_enabled")
    require_confirmation_for_inferred: bool = Field(default=True, description="Require user confirmation before persisting inferred memories")
    confirm_before_remember: Optional[bool] = Field(default=None, description="Alias for require_confirmation_for_inferred")
    max_memories: int = Field(default=1000, ge=10, le=100000, description="Maximum total active memories stored")
    max_retrieved_memories: int = Field(default=5, ge=1, le=50, description="Maximum memories injected into context per turn")
    min_importance_threshold: float = Field(default=0.5, ge=0.0, le=1.0, description="Minimum importance for auto-extraction")
    min_confidence_threshold: float = Field(default=0.6, ge=0.0, le=1.0, description="Minimum confidence for auto-extraction")
    filter_sensitive_data: bool = Field(default=True, description="Strictly strip credentials, API keys, and sensitive tokens")
    embedding_provider: str = Field(default="mock", description="Embedding provider: mock | openai | local")

    @model_validator(mode="after")
    def sync_memory_aliases(self) -> "MemorySettings":
        if self.auto_extract is not None:
            self.auto_extract_enabled = self.auto_extract
        else:
            self.auto_extract = self.auto_extract_enabled
        if self.confirm_before_remember is not None:
            self.require_confirmation_for_inferred = self.confirm_before_remember
        else:
            self.confirm_before_remember = self.require_confirmation_for_inferred
        return self


class VisionSettings(BaseModel):
    """Vision, screen understanding, and OCR configuration."""
    provider: str = Field(default="mock", description="Vision provider: mock | openai | local")
    ocr_provider: str = Field(default="mock", description="OCR provider: mock | local")
    max_image_size_mb: float = Field(default=20.0, ge=1.0, le=100.0, description="Max image file size in MB")
    processing_timeout_seconds: float = Field(default=30.0, ge=5.0, le=300.0, description="Vision request timeout in seconds")
    temp_dir: str = Field(default="data/temp_vision", description="Directory for temporary vision images")
    temp_retention_minutes: int = Field(default=15, ge=1, le=1440, description="Retention duration for temporary images in minutes")
    external_provider_permission: bool = Field(default=False, description="Allow sending images to external cloud vision APIs")
    camera_enabled: bool = Field(default=False, description="Enable webcam/camera capture capabilities (disabled by default)")
    redact_secrets: bool = Field(default=True, description="Automatically redact API keys and secrets from OCR and visual text")
    confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0, description="Minimum confidence score for element detection")
    max_dimension: int = Field(default=3840, ge=640, le=7680, description="Maximum image dimension (width or height) in pixels")


class PluginSettings(BaseModel):
    """Plugin, skill, and external integration configuration."""
    enabled: bool = Field(default=True, description="Enable plugin and skill extensibility subsystem")
    plugin_dirs: list[str] = Field(default_factory=lambda: ["plugins", "skills"], description="Directories to scan for plugins")
    state_file: str = Field(default="data/plugins/plugin_state.json", description="Persistence file for plugin states")
    secrets_file: str = Field(default="data/plugins/secrets.json", description="Isolated encrypted/masked plugin secret storage")
    auto_enable_discovered: bool = Field(default=False, description="Whether to automatically enable newly discovered plugins (discovery is separate from activation)")
    max_execution_timeout_seconds: float = Field(default=30.0, ge=1.0, le=300.0, description="Max execution timeout for plugin tools and hooks")
    allow_network_access: bool = Field(default=True, description="Allow capability-gated network access for integrations")
    enforce_strict_permissions: bool = Field(default=True, description="Strictly forbid plugin tools from exceeding manifest capabilities")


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
    browser: BrowserSettings = Field(default_factory=BrowserSettings)
    memory: MemorySettings = Field(default_factory=MemorySettings)
    vision: VisionSettings = Field(default_factory=VisionSettings)
    plugins: PluginSettings = Field(default_factory=PluginSettings)

    model_config = SettingsConfigDict(
        env_prefix="JARVIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        """True if running in production environment."""
        return self.app.env.lower() == "production"

    @property
    def is_development(self) -> bool:
        """True if running in development environment."""
        return self.app.env.lower() == "development"

    @property
    def is_testing(self) -> bool:
        """True if running in test environment."""
        return self.app.env.lower() in ("test", "testing")

    @model_validator(mode="after")
    def validate_production_hardening(self) -> "Settings":
        """Enforce strict production hardening policies."""
        if self.is_production:
            # Debug mode strictly disabled in production
            self.app.debug = False
            # Security confirmation must be enabled in production
            self.security.require_confirmation = True
            # Restricted execution must be enabled in production
            self.security.restricted_execution = True
            # Debug log level downgraded to INFO in production
            if self.logging.level.upper() == "DEBUG":
                self.logging.level = "INFO"
        return self

