"""Structured logging system for JARVIS.

Outputs structured, redacted log records to console and rotating log files.
Provides component-based contextual logging with explicit event tags.
"""

from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
from typing import Any, Optional

from app.config.paths import resolve_data_path
from app.config.settings import Settings
from app.logging.redaction import redact_sensitive_data, redact_sensitive_text


class StructuredFormatter(logging.Formatter):
    """Custom formatter generating human-readable or JSON formatted logs with redaction."""

    def __init__(self, json_format: bool = False):
        super().__init__()
        self.json_format = json_format

    def format(self, record: logging.LogRecord) -> str:
        # Extract structured fields
        timestamp = datetime.now(timezone.utc).isoformat()
        component = getattr(record, "component", "general")
        event = getattr(record, "event", record.funcName or "log")
        extra_data = getattr(record, "extra_data", {})

        # Redact message and extra data
        message = redact_sensitive_text(record.getMessage())
        if extra_data:
            extra_data = redact_sensitive_data(extra_data)

        error_info: Optional[str] = None
        if record.exc_info:
            error_info = redact_sensitive_text(self.formatException(record.exc_info))

        if self.json_format:
            payload: dict[str, Any] = {
                "timestamp": timestamp,
                "level": record.levelname,
                "component": component,
                "event": event,
                "message": message,
            }
            if extra_data:
                payload["data"] = extra_data
            if error_info:
                payload["error"] = error_info
            return json.dumps(payload, default=str)

        # Human-readable formatted line:
        # [2026-09-25T15:00:00.000Z] [INFO] [lifecycle:startup] Initializing system...
        prefix = f"[{timestamp}] [{record.levelname:<7}] [{component}:{event}] {message}"
        if extra_data:
            prefix += f" | data={json.dumps(extra_data, default=str)}"
        if error_info:
            prefix += f"\n{error_info}"
        return prefix


class JarvisComponentLogger:
    """Component-specific logger adapter adding component and event metadata."""

    def __init__(self, logger: logging.Logger, component: str):
        self._logger = logger
        self.component = component

    def debug(self, message: str, event: str = "debug", **kwargs: Any) -> None:
        self._log(logging.DEBUG, message, event, **kwargs)

    def info(self, message: str, event: str = "info", **kwargs: Any) -> None:
        self._log(logging.INFO, message, event, **kwargs)

    def warning(self, message: str, event: str = "warning", **kwargs: Any) -> None:
        self._log(logging.WARNING, message, event, **kwargs)

    def error(self, message: str, event: str = "error", exc_info: bool = False, **kwargs: Any) -> None:
        self._log(logging.ERROR, message, event, exc_info=exc_info, **kwargs)

    def critical(self, message: str, event: str = "critical", exc_info: bool = False, **kwargs: Any) -> None:
        self._log(logging.CRITICAL, message, event, exc_info=exc_info, **kwargs)

    def _log(
        self,
        level: int,
        message: str,
        event: str,
        exc_info: bool = False,
        **extra_data: Any,
    ) -> None:
        if not self._logger.isEnabledFor(level):
            return
        self._logger.log(
            level,
            message,
            exc_info=exc_info,
            extra={
                "component": self.component,
                "event": event,
                "extra_data": extra_data,
            },
        )


_initialized = False


def setup_logging(settings: Settings) -> None:
    """Initialize root JARVIS logger handlers, levels, and formatters."""
    global _initialized

    root_logger = logging.getLogger("jarvis")
    root_logger.setLevel(getattr(logging, settings.logging.level.upper(), logging.INFO))

    # Clear existing handlers to prevent duplicate lines
    root_logger.handlers.clear()

    formatter = StructuredFormatter(json_format=settings.logging.json_format)

    # Console Handler
    if settings.logging.console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

    # File Handler
    if settings.logging.file_path:
        log_path = resolve_data_path(settings.logging.file_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=str(log_path),
            maxBytes=settings.logging.max_bytes,
            backupCount=settings.logging.backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    _initialized = True


def shutdown_logging() -> None:
    """Flush and close all handlers attached to the jarvis root logger."""
    root_logger = logging.getLogger("jarvis")
    for handler in list(root_logger.handlers):
        try:
            handler.flush()
            handler.close()
        except Exception:
            pass
        root_logger.removeHandler(handler)


def get_logger(component: str) -> JarvisComponentLogger:
    """Retrieve a component-bound logger."""
    base_logger = logging.getLogger(f"jarvis.{component}")
    return JarvisComponentLogger(base_logger, component=component)
