"""Configuration loader and directory manager for JARVIS."""

from functools import lru_cache
from pathlib import Path
from typing import Optional
from app.config.settings import Settings


def ensure_application_directories(settings: Settings, base_dir: Optional[Path] = None) -> None:
    """Ensure all required runtime directories exist."""
    root = base_dir or Path.cwd()

    # Ensure database parent directory
    db_path = root / settings.database.path
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Ensure log directory
    log_path = root / settings.logging.file_path
    log_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retrieve cached global settings instance."""
    settings = Settings()
    ensure_application_directories(settings)
    return settings


def reset_settings() -> None:
    """Clear cached settings for testing purposes."""
    get_settings.cache_clear()
