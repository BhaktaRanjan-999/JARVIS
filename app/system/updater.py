"""Safe, user-controlled update architecture.

Provides release manifest parsing, semantic version comparison, cryptographic
checksum verification, and staged update preparation without silent executable installation.
"""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Optional
from packaging import version
from pydantic import BaseModel, Field

from app.__version__ import __version__
from app.config.paths import get_user_data_dir
from app.logging import get_logger

logger = get_logger("system.updater")


class UpdateManifest(BaseModel):
    """Release metadata defining a published JARVIS update."""
    version: str = Field(description="Target semantic version string (e.g. 1.1.0)")
    release_notes: str = Field(default="", description="Markdown or text release notes")
    published_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    download_url: str = Field(description="Verified HTTPS URL or local path to installer package")
    sha256_checksum: str = Field(description="SHA-256 cryptographic checksum of package")
    min_os_version: str = Field(default="10.0.19041", description="Minimum supported Windows build")
    is_security_patch: bool = Field(default=False, description="Whether update contains critical security fixes")


class UpdateManager:
    """Manages update checks, cryptographic verification, and controlled staging."""

    DEFAULT_UPDATE_DIR = Path("data/updates")

    def __init__(self, base_dir: Optional[Path] = None, current_version: str = __version__):
        self.base_dir = (base_dir or get_user_data_dir()).resolve()
        self.update_dir = self.base_dir / self.DEFAULT_UPDATE_DIR
        self.update_dir.mkdir(parents=True, exist_ok=True)
        self.current_version = current_version

    def is_newer_version(self, target_ver: str) -> bool:
        """Evaluate if target version string is strictly greater than current version."""
        try:
            return version.parse(target_ver) > version.parse(self.current_version)
        except Exception as e:
            logger.warning(f"Error comparing versions ('{target_ver}' vs '{self.current_version}'): {e}")
            return False

    def check_for_updates(self, manifest_dict: dict[str, Any]) -> Optional[UpdateManifest]:
        """Parse update manifest and determine if an update is available."""
        try:
            manifest = UpdateManifest.model_validate(manifest_dict)
            if self.is_newer_version(manifest.version):
                logger.info(
                    f"Update available: v{manifest.version} (current: v{self.current_version})",
                    event="update_available",
                    target_version=manifest.version,
                )
                return manifest
            else:
                logger.info(
                    f"JARVIS is up to date (v{self.current_version}).",
                    event="update_up_to_date",
                )
                return None
        except Exception as e:
            logger.error(f"Failed to parse update manifest: {e}", event="update_manifest_error")
            return None

    def verify_package(self, package_path: Path, expected_hash: str) -> bool:
        """Verify SHA-256 cryptographic checksum of an update installer package."""
        target = package_path.resolve()
        if not target.exists() or not target.is_file():
            logger.warning(f"Update package not found: {target}", event="update_pkg_missing")
            return False

        hasher = hashlib.sha256()
        with open(target, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        calc_hash = hasher.hexdigest().lower()

        is_match = (calc_hash == expected_hash.strip().lower())
        if is_match:
            logger.info(f"Verified package integrity for {target.name}", event="update_pkg_verified")
        else:
            logger.error(
                f"Checksum mismatch for {target.name}: computed={calc_hash}, expected={expected_hash}",
                event="update_pkg_corrupt",
            )
        return is_match

    def stage_update(
        self,
        package_path: Path,
        manifest: UpdateManifest,
    ) -> dict[str, Any]:
        """Stage a verified update package ready for explicit user installation.

        Guarantees that silent automatic execution is blocked and requires user approval.
        """
        if not self.verify_package(package_path, manifest.sha256_checksum):
            raise ValueError("Update package verification failed: checksum mismatch or missing file.")

        staged_manifest_path = self.update_dir / "staged_update.json"
        staged_info = {
            "current_version": self.current_version,
            "target_version": manifest.version,
            "package_path": str(package_path.resolve()),
            "package_filename": package_path.name,
            "sha256": manifest.sha256_checksum,
            "staged_at": datetime.now(timezone.utc).isoformat(),
            "requires_user_approval": True,
            "silent_execution_blocked": True,
            "release_notes": manifest.release_notes,
            "is_security_patch": manifest.is_security_patch,
        }

        with open(staged_manifest_path, "w", encoding="utf-8") as f:
            json.dump(staged_info, f, indent=2)

        logger.info(
            f"Update v{manifest.version} staged at {staged_manifest_path}. Awaiting user approval.",
            event="update_staged",
        )
        return staged_info

    def get_staged_update(self) -> Optional[dict[str, Any]]:
        """Retrieve information on currently staged update if present."""
        staged_manifest_path = self.update_dir / "staged_update.json"
        if not staged_manifest_path.exists():
            return None
        try:
            with open(staged_manifest_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def clear_staged_update(self) -> bool:
        """Clear any staged update files."""
        staged_manifest_path = self.update_dir / "staged_update.json"
        if staged_manifest_path.exists():
            try:
                staged_manifest_path.unlink()
                return True
            except Exception:
                return False
        return True
