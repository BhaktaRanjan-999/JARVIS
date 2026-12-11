"""User data backup and restore manager.

Provides safe point-in-time snapshots of database, automations, and configurations
while strictly excluding secrets and verifying archive integrity with SHA-256 hashes.
"""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any, Optional
import zipfile

from app.__version__ import __version__
from app.config.paths import get_user_data_dir
from app.logging import get_logger

logger = get_logger("system.backup")


class BackupManager:
    """Manages user data snapshots, archive integrity verification, and safe restoration."""

    DEFAULT_BACKUP_DIR = Path("data/backups")

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = (base_dir or get_user_data_dir()).resolve()
        self.backup_dir = self.base_dir / self.DEFAULT_BACKUP_DIR
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _compute_sha256(file_path: Path) -> str:
        """Calculate SHA-256 checksum of a file."""
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()

    def create_backup(self, target_path: Optional[Path] = None) -> Path:
        """Create an integrity-verified zip archive of user data excluding credentials.

        Bundles:
        - SQLite database (via online backup)
        - Plugin state configuration (strictly excluding secrets.json)
        - Settings and metadata manifest
        """
        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        if target_path:
            archive_path = target_path.resolve()
        else:
            archive_path = self.backup_dir / f"jarvis_backup_{timestamp_str}.zip"
        archive_path.parent.mkdir(parents=True, exist_ok=True)

        manifest: dict[str, Any] = {
            "version": __version__,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": {},
            "format": "jarvis-backup-v1",
        }

        # Temp directory for safe SQLite snapshot
        temp_dir = self.backup_dir / f"temp_{timestamp_str}"
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_db_path = temp_dir / "jarvis.db"

        try:
            # 1. Safely snapshot SQLite DB via backup API
            source_db = self.base_dir / "data" / "jarvis.db"
            if source_db.exists():
                try:
                    src_conn = sqlite3.connect(str(source_db))
                    dst_conn = sqlite3.connect(str(temp_db_path))
                    with dst_conn:
                        src_conn.backup(dst_conn)
                    src_conn.close()
                    dst_conn.close()
                except Exception as db_err:
                    logger.warning(f"Online SQLite backup failed, falling back to direct copy: {db_err}")
                    import shutil
                    shutil.copy2(source_db, temp_db_path)

            # 2. Assemble files into ZIP
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
                # Add DB snapshot
                if temp_db_path.exists():
                    db_hash = self._compute_sha256(temp_db_path)
                    manifest["files"]["data/jarvis.db"] = {
                        "sha256": db_hash,
                        "size_bytes": temp_db_path.stat().st_size,
                    }
                    zf.write(temp_db_path, arcname="data/jarvis.db")

                # Add plugin state (EXCLUDING secrets.json)
                plugin_state = self.base_dir / "data" / "plugins" / "plugin_state.json"
                if plugin_state.exists():
                    ps_hash = self._compute_sha256(plugin_state)
                    manifest["files"]["data/plugins/plugin_state.json"] = {
                        "sha256": ps_hash,
                        "size_bytes": plugin_state.stat().st_size,
                    }
                    zf.write(plugin_state, arcname="data/plugins/plugin_state.json")

                # Write manifest to zip
                zf.writestr("backup_manifest.json", json.dumps(manifest, indent=2))

            logger.info(
                f"Successfully created backup archive '{archive_path.name}' ({len(manifest['files'])} files).",
                event="backup_created",
                archive=str(archive_path),
            )
            return archive_path

        finally:
            # Clean up temp snapshot
            if temp_db_path.exists():
                try:
                    temp_db_path.unlink()
                except Exception:
                    pass
            if temp_dir.exists():
                try:
                    temp_dir.rmdir()
                except Exception:
                    pass

    def verify_backup(self, backup_path: Path) -> tuple[bool, str, Optional[dict[str, Any]]]:
        """Validate backup archive integrity, manifest, and file checksums.

        Returns (is_valid, reason_or_message, manifest_data).
        """
        backup_file = backup_path.resolve()
        if not backup_file.exists():
            return False, f"Backup file '{backup_file}' does not exist.", None

        if not zipfile.is_zipfile(backup_file):
            return False, "Selected file is not a valid zip archive.", None

        try:
            with zipfile.ZipFile(backup_file, "r") as zf:
                # Check for manifest
                if "backup_manifest.json" not in zf.namelist():
                    return False, "Archive missing 'backup_manifest.json'. Corrupt or invalid backup.", None

                manifest_bytes = zf.read("backup_manifest.json")
                manifest = json.loads(manifest_bytes.decode("utf-8"))

                # Check format
                if manifest.get("format") != "jarvis-backup-v1":
                    return False, f"Unsupported backup format: {manifest.get('format')}", None

                # Verify each file checksum
                for arcname, meta in manifest.get("files", {}).items():
                    if arcname not in zf.namelist():
                        return False, f"Missing expected file '{arcname}' in archive.", None
                    content = zf.read(arcname)
                    calc_hash = hashlib.sha256(content).hexdigest()
                    expected_hash = meta.get("sha256")
                    if calc_hash != expected_hash:
                        return (
                            False,
                            f"Integrity check failed for '{arcname}' (hash mismatch).",
                            None,
                        )

            return True, "Backup integrity verified successfully.", manifest

        except Exception as e:
            return False, f"Failed to read backup archive: {e}", None

    def restore_backup(
        self,
        backup_path: Path,
        target_dir: Optional[Path] = None,
    ) -> dict[str, Any]:
        """Restore verified user data from archive into target application directory."""
        target = (target_dir or self.base_dir).resolve()
        is_valid, msg, manifest = self.verify_backup(backup_path)
        if not is_valid:
            logger.error(f"Cannot restore invalid backup: {msg}", event="backup_restore_rejected")
            raise ValueError(f"Backup validation failed: {msg}")

        restored_files = []
        with zipfile.ZipFile(backup_path, "r") as zf:
            for arcname in zf.namelist():
                if arcname == "backup_manifest.json":
                    continue
                # Path traversal guard for ZIP extraction
                extracted_dest = (target / arcname).resolve()
                if not str(extracted_dest).startswith(str(target)):
                    raise ValueError(f"Path traversal detected in archive entry: {arcname}")

                extracted_dest.parent.mkdir(parents=True, exist_ok=True)
                with open(extracted_dest, "wb") as out_f:
                    out_f.write(zf.read(arcname))
                restored_files.append(arcname)

        logger.info(
            f"Restored {len(restored_files)} files from '{backup_path.name}'",
            event="backup_restored",
        )
        return {
            "success": True,
            "backup_version": manifest.get("version"),
            "restored_files": restored_files,
            "created_at": manifest.get("created_at"),
        }

    def list_backups(self) -> list[dict[str, Any]]:
        """List all discoverable backups with metadata."""
        backups = []
        for file in self.backup_dir.glob("*.zip"):
            is_valid, _, manifest = self.verify_backup(file)
            backups.append({
                "path": str(file),
                "filename": file.name,
                "size_bytes": file.stat().st_size,
                "modified": file.stat().st_mtime,
                "is_valid": is_valid,
                "version": manifest.get("version") if manifest else "unknown",
                "created_at": manifest.get("created_at") if manifest else None,
            })
        backups.sort(key=lambda x: x["modified"], reverse=True)
        return backups
