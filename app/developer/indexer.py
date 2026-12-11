"""Project indexing service categorizing source, test, config, and doc files safely."""

import fnmatch
import os
from pathlib import Path
from typing import Optional

from app.developer.models import FileIndexItem, ProjectIndex
from app.developer.secrets import SecretProtector
from app.logging import get_logger

logger = get_logger("developer.indexer")


class ProjectIndexer:
    """Recursively scans and indexes files in a workspace, respecting ignore and secret policies."""

    DEFAULT_IGNORED_DIRS: set[str] = {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "env",
        ".env",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        "dist",
        "build",
        "target",
        "out",
        ".idea",
        ".vscode",
        ".next",
        ".nuxt",
        "coverage",
        ".cache",
    }

    FILE_EXTENSIONS: dict[str, str] = {
        # Source
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "JavaScript",
        ".ts": "TypeScript",
        ".tsx": "TypeScript",
        ".java": "Java",
        ".c": "C",
        ".cpp": "C++",
        ".h": "C/C++ Header",
        ".cs": "C#",
        ".go": "Go",
        ".rs": "Rust",
        ".php": "PHP",
        ".rb": "Ruby",
        ".swift": "Swift",
        ".kt": "Kotlin",
        ".sql": "SQL",
        ".html": "HTML",
        ".css": "CSS",
        ".scss": "SCSS",
        # Config
        ".json": "JSON",
        ".yaml": "YAML",
        ".yml": "YAML",
        ".toml": "TOML",
        ".ini": "INI",
        ".cfg": "Config",
        ".xml": "XML",
        # Docs
        ".md": "Markdown",
        ".rst": "reStructuredText",
        ".txt": "Text",
    }

    def __init__(self, secret_protector: Optional[SecretProtector] = None):
        self.secret_protector = secret_protector or SecretProtector()

    def index_workspace(
        self,
        root_path: str | Path,
        workspace_id: str = "default",
        max_files: int = 5000,
        custom_ignores: Optional[set[str]] = None,
    ) -> ProjectIndex:
        """Scan workspace and generate categorized project index."""
        root = Path(root_path).resolve()
        ignored_dirs = set(self.DEFAULT_IGNORED_DIRS)
        if custom_ignores:
            ignored_dirs.update(custom_ignores)

        # Load .gitignore if present
        gitignore_patterns = self._load_gitignore(root)

        indexed_files: list[FileIndexItem] = []
        category_counts: dict[str, int] = {
            "source": 0,
            "config": 0,
            "test": 0,
            "doc": 0,
            "dependency": 0,
        }
        language_counts: dict[str, int] = {}

        for dirpath, dirnames, filenames in os.walk(root):
            # Prune ignored directories in-place
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in ignored_dirs and not self.secret_protector.is_secret_file(d)
            ]

            for fname in filenames:
                if len(indexed_files) >= max_files:
                    break

                full_path = Path(dirpath) / fname
                rel_path = full_path.relative_to(root).as_posix()

                # Check secret file policy
                if self.secret_protector.is_secret_file(full_path):
                    continue

                # Check gitignore patterns
                if self._matches_gitignore(rel_path, gitignore_patterns):
                    continue

                category = self._classify_file(rel_path, fname)
                size = full_path.stat().st_size if full_path.exists() else 0
                ext = full_path.suffix.lower()
                lang = self.FILE_EXTENSIONS.get(ext)

                item = FileIndexItem(
                    relative_path=rel_path,
                    file_type=category,
                    size_bytes=size,
                    language=lang,
                )
                indexed_files.append(item)
                category_counts[category] = category_counts.get(category, 0) + 1

                if lang:
                    language_counts[lang] = language_counts.get(lang, 0) + 1

        return ProjectIndex(
            workspace_id=workspace_id,
            total_files=len(indexed_files),
            categories=category_counts,
            files=indexed_files,
            languages=language_counts,
        )

    def _classify_file(self, rel_path: str, fname: str) -> str:
        """Classify file into 'test', 'dependency', 'config', 'doc', or 'source'."""
        lower_name = fname.lower()
        lower_rel = rel_path.lower()

        # Dependencies
        if lower_name in (
            "requirements.txt", "package.json", "package-lock.json",
            "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "pom.xml",
            "build.gradle", "build.gradle.kts", "pipfile", "pipfile.lock",
            "gemfile", "gemfile.lock", "go.mod", "go.sum", "cargo.toml", "cargo.lock",
        ):
            return "dependency"

        # Tests
        if (
            "test" in lower_name
            or "spec" in lower_name
            or "/tests/" in lower_rel
            or "/test/" in lower_rel
            or lower_rel.startswith("tests/")
            or lower_rel.startswith("test/")
        ):
            return "test"

        # Docs
        if lower_name.endswith((".md", ".rst", ".txt", ".adoc")) or "/docs/" in lower_rel:
            return "doc"

        # Config
        if lower_name in (
            "dockerfile", "docker-compose.yml", "docker-compose.yaml",
            ".editorconfig", "makefile", "procfile",
        ) or lower_name.endswith((".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".xml")):
            return "config"

        # Default to source if recognized code extension
        ext = Path(fname).suffix.lower()
        if ext in self.FILE_EXTENSIONS:
            return "source"

        return "source"

    def _load_gitignore(self, root: Path) -> list[str]:
        gi = root / ".gitignore"
        if not gi.is_file():
            return []
        try:
            lines = gi.read_text(encoding="utf-8", errors="replace").splitlines()
            patterns = []
            for line in lines:
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    patterns.append(stripped)
            return patterns
        except Exception:
            return []

    def _matches_gitignore(self, rel_path: str, patterns: list[str]) -> bool:
        for p in patterns:
            cleaned = p.rstrip("/")
            if fnmatch.fnmatch(rel_path, cleaned) or fnmatch.fnmatch(Path(rel_path).name, cleaned):
                return True
        return False
