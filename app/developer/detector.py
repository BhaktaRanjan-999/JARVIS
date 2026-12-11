"""Automatic project type, language, framework, and dependency detector."""

import json
from pathlib import Path
import re
from typing import Optional

from app.developer.models import ProjectMetadata, ProjectType
from app.logging import get_logger

logger = get_logger("developer.detector")


class ProjectDetector:
    """Inspects a project workspace directory to detect frameworks, languages, and metadata."""

    @classmethod
    def detect(cls, root_path: str | Path) -> ProjectMetadata:
        """Analyze files in project directory and return structured metadata."""
        root = Path(root_path).resolve()

        languages: set[str] = set()
        frameworks: set[str] = set()
        dependencies: list[str] = []
        entry_points: list[str] = []
        test_frameworks: set[str] = set()
        config_files: list[str] = []
        package_manager: Optional[str] = None
        detected_type = ProjectType.GENERIC

        # 1. Check Git
        is_git = (root / ".git").is_dir()
        git_info = None
        if is_git:
            git_info = cls._read_basic_git_info(root)

        # 2. Check Node / Next.js
        pkg_json = root / "package.json"
        if pkg_json.is_file():
            config_files.append("package.json")
            languages.add("JavaScript")
            detected_type = ProjectType.NODE
            package_manager = "npm"
            if (root / "yarn.lock").is_file():
                package_manager = "yarn"
            elif (root / "pnpm-lock.yaml").is_file():
                package_manager = "pnpm"

            if (root / "tsconfig.json").is_file():
                languages.add("TypeScript")
                config_files.append("tsconfig.json")

            try:
                with open(pkg_json, "r", encoding="utf-8", errors="replace") as f:
                    data = json.load(f)
                    deps = data.get("dependencies", {})
                    dev_deps = data.get("devDependencies", {})
                    all_deps = {**deps, **dev_deps}
                    dependencies.extend(list(all_deps.keys())[:50])

                    if "next" in all_deps or any((root / f"next.config.{ext}").is_file() for ext in ("js", "ts", "mjs")):
                        detected_type = ProjectType.NEXTJS
                        frameworks.add("Next.js")
                    if "react" in all_deps:
                        frameworks.add("React")
                    if "express" in all_deps:
                        frameworks.add("Express")
                    if "vue" in all_deps:
                        frameworks.add("Vue")

                    # Check test frameworks in scripts or devDependencies
                    if "jest" in all_deps or "jest" in str(data.get("scripts", {})):
                        test_frameworks.add("Jest")
                    if "vitest" in all_deps or "vitest" in str(data.get("scripts", {})):
                        test_frameworks.add("Vitest")
                    if "mocha" in all_deps:
                        test_frameworks.add("Mocha")

                    # Entry points
                    if "main" in data:
                        entry_points.append(data["main"])
            except Exception as e:
                logger.debug(f"Error reading package.json: {e}")

        # 3. Check Python / FastAPI
        pyproject = root / "pyproject.toml"
        requirements = root / "requirements.txt"
        setup_py = root / "setup.py"
        is_python = pyproject.is_file() or requirements.is_file() or setup_py.is_file() or any(root.glob("*.py"))

        if is_python:
            languages.add("Python")
            if detected_type in (ProjectType.GENERIC, ProjectType.UNKNOWN):
                detected_type = ProjectType.PYTHON
            package_manager = package_manager or "pip"

            if pyproject.is_file():
                config_files.append("pyproject.toml")
                content = pyproject.read_text(encoding="utf-8", errors="replace")
                if "poetry" in content.lower():
                    package_manager = "poetry"
                if "pytest" in content.lower():
                    test_frameworks.add("pytest")
                if "fastapi" in content.lower():
                    frameworks.add("FastAPI")
                    detected_type = ProjectType.FASTAPI
                if "flask" in content.lower():
                    frameworks.add("Flask")
                if "django" in content.lower():
                    frameworks.add("Django")

            if requirements.is_file():
                config_files.append("requirements.txt")
                try:
                    lines = requirements.read_text(encoding="utf-8", errors="replace").splitlines()
                    for line in lines:
                        cleaned = line.split("==")[0].split(">=")[0].split("<=")[0].strip()
                        if cleaned and not cleaned.startswith("#"):
                            dependencies.append(cleaned)
                            lower = cleaned.lower()
                            if lower == "fastapi":
                                frameworks.add("FastAPI")
                                detected_type = ProjectType.FASTAPI
                            elif lower == "flask":
                                frameworks.add("Flask")
                            elif lower == "django":
                                frameworks.add("Django")
                            elif lower == "pytest":
                                test_frameworks.add("pytest")
                except Exception:
                    pass

            if (root / "Pipfile").is_file():
                config_files.append("Pipfile")
                package_manager = "pipenv"

            # Common Python entry points
            for ep in ("main.py", "app.py", "run.py", "cli.py", "wsgi.py", "asgi.py"):
                if (root / ep).is_file():
                    entry_points.append(ep)

        # 4. Check Java
        pom = root / "pom.xml"
        gradle = root / "build.gradle"
        gradle_kts = root / "build.gradle.kts"
        if pom.is_file() or gradle.is_file() or gradle_kts.is_file() or any(root.glob("src/main/java")):
            languages.add("Java")
            detected_type = ProjectType.JAVA
            if pom.is_file():
                config_files.append("pom.xml")
                package_manager = "maven"
            if gradle.is_file() or gradle_kts.is_file():
                config_files.append("build.gradle")
                package_manager = "gradle"
            test_frameworks.add("JUnit")

        # 5. Fallback check for common test dirs
        if (root / "tests").is_dir() or (root / "test").is_dir():
            if "Python" in languages and not test_frameworks:
                test_frameworks.add("pytest")

        # Default fallback
        if not languages:
            if is_git:
                detected_type = ProjectType.GIT
            else:
                detected_type = ProjectType.GENERIC

        return ProjectMetadata(
            project_type=detected_type,
            languages=sorted(list(languages)),
            frameworks=sorted(list(frameworks)),
            dependencies=dependencies[:50],
            entry_points=entry_points,
            test_frameworks=sorted(list(test_frameworks)),
            config_files=config_files,
            package_manager=package_manager,
            git_info=git_info,
        )

    @classmethod
    def _read_basic_git_info(cls, root: Path) -> dict[str, str]:
        """Read current branch and HEAD from .git directory safely."""
        head_file = root / ".git" / "HEAD"
        branch = "unknown"
        if head_file.is_file():
            try:
                content = head_file.read_text(encoding="utf-8", errors="replace").strip()
                if content.startswith("ref: refs/heads/"):
                    branch = content.replace("ref: refs/heads/", "")
                else:
                    branch = content[:8]  # Detached HEAD SHA
            except Exception:
                pass
        return {"branch": branch, "is_git": True}
