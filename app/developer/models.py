"""Core domain models and enums for the JARVIS developer subsystem."""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class ProjectType(str, Enum):
    PYTHON = "python"
    NODE = "node"
    FASTAPI = "fastapi"
    NEXTJS = "nextjs"
    JAVA = "java"
    GIT = "git"
    GENERIC = "generic"
    UNKNOWN = "unknown"


class RiskLevel(str, Enum):
    SAFE = "safe"
    CONFIRM_REQUIRED = "confirm_required"
    DANGEROUS_BLOCKED = "dangerous_blocked"


@dataclass
class Workspace:
    """Represents an approved developer project workspace."""
    id: str
    name: str
    root_path: Path
    project_type: ProjectType = ProjectType.UNKNOWN
    allowed_paths: list[Path] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    last_opened_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "root_path": str(self.root_path),
            "project_type": self.project_type.value,
            "allowed_paths": [str(p) for p in self.allowed_paths],
            "config": self.config,
            "last_opened_at": self.last_opened_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class ProjectMetadata:
    """Structured architectural information about a detected project."""
    project_type: ProjectType
    languages: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    entry_points: list[str] = field(default_factory=list)
    test_frameworks: list[str] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    package_manager: Optional[str] = None
    git_info: Optional[dict[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_type": self.project_type.value,
            "languages": self.languages,
            "frameworks": self.frameworks,
            "dependencies": self.dependencies,
            "entry_points": self.entry_points,
            "test_frameworks": self.test_frameworks,
            "config_files": self.config_files,
            "package_manager": self.package_manager,
            "git_info": self.git_info,
        }


@dataclass
class FileIndexItem:
    """A single indexed file within a workspace."""
    relative_path: str
    file_type: str  # 'source', 'config', 'test', 'doc', 'dependency', 'git'
    size_bytes: int
    language: Optional[str] = None


@dataclass
class ProjectIndex:
    """Summary of indexed files and categories for a project."""
    workspace_id: str
    total_files: int
    categories: dict[str, int] = field(default_factory=dict)
    files: list[FileIndexItem] = field(default_factory=list)
    languages: dict[str, int] = field(default_factory=dict)


@dataclass
class CodeSearchMatch:
    """A search hit inside a source code file."""
    file_path: str
    line_number: int
    line_content: str
    context_before: list[str] = field(default_factory=list)
    context_after: list[str] = field(default_factory=list)


@dataclass
class CommandClassification:
    """Security classification of a requested terminal command."""
    executable: str
    arguments: list[str]
    risk_level: RiskLevel
    reason: str
    raw_command: str


@dataclass
class ExecutionResult:
    """Structured result of executing a terminal or test command."""
    success: bool
    exit_code: int
    stdout: str
    stderr: str
    duration: float


@dataclass
class CodePatch:
    """A structured code patch with diff preview and recovery backup."""
    id: str
    workspace_id: str
    file_path: str
    original_content: str
    modified_content: str
    diff: str
    status: str = "preview"  # 'preview', 'applied', 'rejected', 'reverted'
    backup_path: Optional[str] = None
    created_at: Optional[str] = None


@dataclass
class TestResult:
    """Structured test suite execution report."""
    success: bool
    exit_code: int
    passed: int = 0
    failed: int = 0
    errors: int = 0
    duration: float = 0.0
    summary: str = ""
    raw_output: str = ""


@dataclass
class ErrorDiagnosis:
    """Diagnostic analysis of an application or test error."""
    error_type: str
    error_message: str
    explanation: str
    suggested_fix: str
    source_file: Optional[str] = None
    line_number: Optional[int] = None
    relevant_code_snippet: Optional[str] = None
