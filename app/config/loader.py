"""Configuration loader and directory manager for JARVIS."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.config.paths import get_user_data_dir, migrate_legacy_data_if_needed
from app.config.settings import Settings


def ensure_application_directories(settings: Settings, base_dir: Optional[Path] = None) -> None:
    """Ensure all required runtime directories exist within user data root."""
    root = base_dir or get_user_data_dir()

    # Safe migration of legacy data if needed (never overwrites, never deletes)
    migrate_legacy_data_if_needed(root)

    # Ensure database parent directory
    db_p = Path(settings.database.path)
    if str(db_p) != ":memory:":
        db_path = db_p if db_p.is_absolute() else root / db_p
        db_path.parent.mkdir(parents=True, exist_ok=True)

    # Ensure log directory
    log_p = Path(settings.logging.file_path)
    log_path = log_p if log_p.is_absolute() else root / log_p
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Ensure browser downloads directory
    download_p = Path(settings.browser.download_dir)
    download_path = download_p if download_p.is_absolute() else root / download_p
    download_path.mkdir(parents=True, exist_ok=True)

    # Ensure vision temp directory
    vision_temp_p = Path(settings.vision.temp_dir)
    vision_temp_path = vision_temp_p if vision_temp_p.is_absolute() else root / vision_temp_p
    vision_temp_path.mkdir(parents=True, exist_ok=True)

    # Ensure screenshots directory
    screenshots_path = root / "data" / "screenshots"
    screenshots_path.mkdir(parents=True, exist_ok=True)

    # Ensure backups directory
    backups_path = root / "data" / "backups"
    backups_path.mkdir(parents=True, exist_ok=True)

    # Ensure plugin directories (Phase 14)
    (root / "data" / "plugins").mkdir(parents=True, exist_ok=True)
    for pdir in settings.plugins.plugin_dirs:
        p_rel = Path(pdir)
        if not p_rel.is_absolute():
            (root / p_rel).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retrieve cached global settings instance."""
    settings = Settings()
    ensure_application_directories(settings)
    return settings


def reset_settings() -> None:
    """Clear cached settings for testing purposes."""
    get_settings.cache_clear()
