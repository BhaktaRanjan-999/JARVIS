"""Developer and coding agent subsystem for JARVIS."""

from app.developer.models import (
    CodePatch,
    CodeSearchMatch,
    CommandClassification,
    ErrorDiagnosis,
    ExecutionResult,
    FileIndexItem,
    ProjectIndex,
    ProjectMetadata,
    ProjectType,
    RiskLevel,
    TestResult,
    Workspace,
)
from app.developer.secrets import SecretProtector
from app.developer.workspace import WorkspaceManager, WorkspaceSecurityError
from app.developer.detector import ProjectDetector
from app.developer.indexer import ProjectIndexer
from app.developer.code_reader import CodeReader
from app.developer.terminal import ControlledTerminal, TerminalSecurityError
from app.developer.code_editor import CodeEditor
from app.developer.test_runner import TestRunner
from app.developer.git_manager import GitManager
from app.developer.analyzer import ProjectAnalyzer
from app.developer.iterative_debugger import IterativeDebugger
from app.developer.github_mock import BaseGitHubService, MockGitHubService

__all__ = [
    "CodePatch",
    "CodeSearchMatch",
    "CommandClassification",
    "ErrorDiagnosis",
    "ExecutionResult",
    "FileIndexItem",
    "ProjectIndex",
    "ProjectMetadata",
    "ProjectType",
    "RiskLevel",
    "TestResult",
    "Workspace",
    "SecretProtector",
    "WorkspaceManager",
    "WorkspaceSecurityError",
    "ProjectDetector",
    "ProjectIndexer",
    "CodeReader",
    "ControlledTerminal",
    "TerminalSecurityError",
    "CodeEditor",
    "TestRunner",
    "GitManager",
    "ProjectAnalyzer",
    "IterativeDebugger",
    "BaseGitHubService",
    "MockGitHubService",
]
