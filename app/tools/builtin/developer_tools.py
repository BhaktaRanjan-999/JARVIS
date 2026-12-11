"""Controlled developer tools for workspace management, code inspection, editing, testing, and git."""

from pathlib import Path
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.developer.analyzer import ProjectAnalyzer
from app.developer.code_editor import CodeEditor
from app.developer.code_reader import CodeReader
from app.developer.detector import ProjectDetector
from app.developer.git_manager import GitManager
from app.developer.models import RiskLevel
from app.developer.terminal import ControlledTerminal
from app.developer.test_runner import TestRunner
from app.developer.workspace import WorkspaceManager
from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.developer")


def _get_arg(params: Any, key: str, default: Any = None) -> Any:
    """Extract parameter value whether params is a Pydantic model or dict."""
    if isinstance(params, dict):
        return params.get(key, default)
    val = getattr(params, key, default)
    return default if val is None else val


# -----------------------------------------------------------------------------
# 1. Open Workspace Tool
# -----------------------------------------------------------------------------
class OpenWorkspaceInput(BaseModel):
    root_path: str = Field(..., description="Absolute or relative path to project root directory")
    name: Optional[str] = Field(default=None, description="Optional custom name for project")


class OpenWorkspaceTool(BaseTool):
    """Open or set the active project workspace directory."""

    def __init__(self, workspace_manager: Optional[WorkspaceManager] = None):
        self.workspace_manager = workspace_manager

    @property
    def name(self) -> str:
        return "open_workspace"

    @property
    def description(self) -> str:
        return "Open or set an active project workspace directory for inspection and coding operations."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return OpenWorkspaceInput

    def execute(self, params: Any) -> ToolResult:
        if not self.workspace_manager:
            return ToolResult.fail("WorkspaceManager is not available.")
        try:
            root_path = _get_arg(params, "root_path", "")
            name = _get_arg(params, "name")
            ws = self.workspace_manager.open_workspace(root_path=root_path, name=name)
            meta = ProjectDetector.detect(ws.root_path)
            ws.project_type = meta.project_type
            return ToolResult.ok(
                data={
                    "workspace": ws.to_dict(),
                    "metadata": meta.to_dict(),
                },
                message=f"Opened workspace '{ws.name}' at '{ws.root_path}' (Type: {meta.project_type.value})",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to open workspace: {e}")


# -----------------------------------------------------------------------------
# 2. Get Workspace Info Tool
# -----------------------------------------------------------------------------
class GetWorkspaceInfoInput(BaseModel):
    pass


class GetWorkspaceInfoTool(BaseTool):
    """Retrieve details and metadata for currently active workspace."""

    def __init__(self, workspace_manager: Optional[WorkspaceManager] = None):
        self.workspace_manager = workspace_manager

    @property
    def name(self) -> str:
        return "get_workspace_info"

    @property
    def description(self) -> str:
        return "Get path, configuration, and detected project metadata of active workspace."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GetWorkspaceInfoInput

    def execute(self, params: Any) -> ToolResult:
        if not self.workspace_manager:
            return ToolResult.fail("WorkspaceManager is not available.")
        ws = self.workspace_manager.get_active_workspace()
        if not ws:
            return ToolResult.fail("No active workspace is currently opened.")
        meta = ProjectDetector.detect(ws.root_path)
        return ToolResult.ok(
            data={"workspace": ws.to_dict(), "metadata": meta.to_dict()},
            message=f"Active workspace: {ws.name} ({ws.root_path})",
        )


# -----------------------------------------------------------------------------
# 3. Analyze Project Tool
# -----------------------------------------------------------------------------
class AnalyzeProjectInput(BaseModel):
    pass


class AnalyzeProjectTool(BaseTool):
    """Analyze architecture, dependencies, frameworks, and modules of active workspace."""

    def __init__(self, analyzer: Optional[ProjectAnalyzer] = None):
        self.analyzer = analyzer

    @property
    def name(self) -> str:
        return "analyze_project"

    @property
    def description(self) -> str:
        return "Analyze project structure, dependencies, frameworks, entry points, and tests."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return AnalyzeProjectInput

    def execute(self, params: Any) -> ToolResult:
        if not self.analyzer:
            return ToolResult.fail("ProjectAnalyzer is not available.")
        try:
            analysis = self.analyzer.analyze_project()
            return ToolResult.ok(
                data=analysis,
                message=analysis.get("summary_markdown", "Project analysis complete."),
            )
        except Exception as e:
            return ToolResult.fail(f"Project analysis failed: {e}")


# -----------------------------------------------------------------------------
# 4. Read Source File Tool
# -----------------------------------------------------------------------------
class ReadSourceFileInput(BaseModel):
    file_path: str = Field(..., description="Workspace-relative or absolute file path to read")
    start_line: Optional[int] = Field(default=1, ge=1, description="Starting line number (1-based)")
    end_line: Optional[int] = Field(default=None, description="Ending line number (inclusive)")
    max_lines: Optional[int] = Field(default=300, description="Max lines to return to prevent prompt bloat")


class ReadSourceFileTool(BaseTool):
    """Read a bounded range of lines from a workspace source file."""

    def __init__(self, code_reader: Optional[CodeReader] = None):
        self.code_reader = code_reader

    @property
    def name(self) -> str:
        return "read_source_file"

    @property
    def description(self) -> str:
        return "Read relevant lines or sections of a source file safely without secret exposure."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ReadSourceFileInput

    def execute(self, params: Any) -> ToolResult:
        if not self.code_reader:
            return ToolResult.fail("CodeReader is not available.")
        try:
            res = self.code_reader.read_file(
                file_path=_get_arg(params, "file_path", ""),
                start_line=_get_arg(params, "start_line", 1) or 1,
                end_line=_get_arg(params, "end_line"),
                max_lines=_get_arg(params, "max_lines", 300) or 300,
            )
            return ToolResult.ok(
                data=res,
                message=f"Read {res['line_count']} lines from {res['relative_path']}",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to read file: {e}")


# -----------------------------------------------------------------------------
# 5. Search Code Tool
# -----------------------------------------------------------------------------
class SearchCodeInput(BaseModel):
    query: str = Field(..., description="Text or regex to search across workspace code")
    path_pattern: Optional[str] = Field(default=None, description="Optional regex to filter relative file paths")
    is_regex: Optional[bool] = Field(default=False, description="Treat query as a regular expression")
    max_results: Optional[int] = Field(default=30, ge=1, le=100, description="Maximum matches to return")


class SearchCodeTool(BaseTool):
    """Search text or regex patterns across workspace files with surrounding context."""

    def __init__(self, code_reader: Optional[CodeReader] = None):
        self.code_reader = code_reader

    @property
    def name(self) -> str:
        return "search_code"

    @property
    def description(self) -> str:
        return "Search source code for identifiers, endpoints, or keywords with context lines."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return SearchCodeInput

    def execute(self, params: Any) -> ToolResult:
        if not self.code_reader:
            return ToolResult.fail("CodeReader is not available.")
        try:
            matches = self.code_reader.search_code(
                query=_get_arg(params, "query", ""),
                path_pattern=_get_arg(params, "path_pattern"),
                is_regex=_get_arg(params, "is_regex", False) or False,
                max_results=_get_arg(params, "max_results", 30) or 30,
            )
            match_dicts = [
                {
                    "file_path": m.file_path,
                    "line_number": m.line_number,
                    "line_content": m.line_content,
                    "context_before": m.context_before,
                    "context_after": m.context_after,
                }
                for m in matches
            ]
            return ToolResult.ok(
                data={"total_matches": len(matches), "matches": match_dicts},
                message=f"Found {len(matches)} match(es) for '{_get_arg(params, 'query')}'",
            )
        except Exception as e:
            return ToolResult.fail(f"Search failed: {e}")


# -----------------------------------------------------------------------------
# 6. Find Definitions Tool
# -----------------------------------------------------------------------------
class FindDefinitionsInput(BaseModel):
    symbol_name: str = Field(..., description="Identifier name to find definitions for (function, class, etc.)")


class FindDefinitionsTool(BaseTool):
    """Locate definitions (functions, classes, interfaces) for an identifier."""

    def __init__(self, code_reader: Optional[CodeReader] = None):
        self.code_reader = code_reader

    @property
    def name(self) -> str:
        return "find_definitions"

    @property
    def description(self) -> str:
        return "Find definitions of functions, classes, or symbols in the project."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return FindDefinitionsInput

    def execute(self, params: Any) -> ToolResult:
        if not self.code_reader:
            return ToolResult.fail("CodeReader is not available.")
        try:
            symbol = _get_arg(params, "symbol_name", "")
            matches = self.code_reader.find_definitions(symbol)
            match_dicts = [
                {"file_path": m.file_path, "line_number": m.line_number, "line_content": m.line_content}
                for m in matches
            ]
            return ToolResult.ok(
                data={"symbol": symbol, "matches": match_dicts},
                message=f"Found {len(matches)} definition(s) for '{symbol}'",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed finding definitions: {e}")


# -----------------------------------------------------------------------------
# 7. Run Terminal Command Tool
# -----------------------------------------------------------------------------
class RunTerminalCommandInput(BaseModel):
    command: str = Field(..., description="Controlled developer shell command to execute in workspace")


class RunTerminalCommandTool(BaseTool):
    """Execute a controlled developer terminal command with risk evaluation."""

    def __init__(self, terminal: Optional[ControlledTerminal] = None):
        self.terminal = terminal

    @property
    def name(self) -> str:
        return "run_terminal_command"

    @property
    def description(self) -> str:
        return "Execute an approved development command (pytest, git, npm, etc.) within workspace boundaries."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return RunTerminalCommandInput

    def execute(self, params: Any) -> ToolResult:
        if not self.terminal:
            return ToolResult.fail("ControlledTerminal is not available.")
        cmd = _get_arg(params, "command", "")
        classification = self.terminal.classify_command(cmd)

        if classification.risk_level == RiskLevel.DANGEROUS_BLOCKED:
            return ToolResult.fail(f"Command blocked by security policy: {classification.reason}")

        try:
            res = self.terminal.execute(cmd)
            data = {
                "success": res.success,
                "exit_code": res.exit_code,
                "stdout": res.stdout,
                "stderr": res.stderr,
                "duration": res.duration,
            }
            if res.success:
                return ToolResult.ok(data=data, message=f"Command '{cmd}' completed with exit code 0 ({res.duration}s)")
            else:
                return ToolResult.ok(data=data, message=f"Command '{cmd}' exited with code {res.exit_code}: {res.stderr or res.stdout}")
        except Exception as e:
            return ToolResult.fail(f"Execution failed: {e}")


# -----------------------------------------------------------------------------
# 8. Preview Code Edit Tool
# -----------------------------------------------------------------------------
class PreviewCodeEditInput(BaseModel):
    file_path: str = Field(..., description="Target file path in workspace")
    target_snippet: str = Field(..., description="Existing code snippet to replace")
    replacement_snippet: str = Field(..., description="New code snippet to insert")


class PreviewCodeEditTool(BaseTool):
    """Generate a unified diff preview for a proposed file modification without writing to disk."""

    def __init__(self, code_editor: Optional[CodeEditor] = None):
        self.code_editor = code_editor

    @property
    def name(self) -> str:
        return "preview_code_edit"

    @property
    def description(self) -> str:
        return "Preview unified diff for a proposed targeted code replacement without applying changes."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return PreviewCodeEditInput

    def execute(self, params: Any) -> ToolResult:
        if not self.code_editor:
            return ToolResult.fail("CodeEditor is not available.")
        try:
            patch = self.code_editor.modify_snippet(
                file_path=_get_arg(params, "file_path", ""),
                target_snippet=_get_arg(params, "target_snippet", ""),
                replacement_snippet=_get_arg(params, "replacement_snippet", ""),
            )
            return ToolResult.ok(
                data={
                    "patch_id": patch.id,
                    "file_path": patch.file_path,
                    "diff": patch.diff,
                    "status": "preview",
                },
                message=f"Diff preview generated for {patch.file_path}:\n{patch.diff}",
            )
        except Exception as e:
            return ToolResult.fail(f"Preview failed: {e}")


# -----------------------------------------------------------------------------
# 9. Apply Code Edit Tool
# -----------------------------------------------------------------------------
class ApplyCodeEditInput(BaseModel):
    file_path: str = Field(..., description="Target file path in workspace")
    target_snippet: str = Field(..., description="Existing code snippet to replace")
    replacement_snippet: str = Field(..., description="New code snippet to insert")


class ApplyCodeEditTool(BaseTool):
    """Apply a code modification with unified diff and automatic rollback backup (Requires Confirmation)."""

    def __init__(self, code_editor: Optional[CodeEditor] = None):
        self.code_editor = code_editor

    @property
    def name(self) -> str:
        return "apply_code_edit"

    @property
    def description(self) -> str:
        return "Apply a code modification to a workspace file with automated backup (requires user confirmation)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ApplyCodeEditInput

    def execute(self, params: Any) -> ToolResult:
        if not self.code_editor:
            return ToolResult.fail("CodeEditor is not available.")
        try:
            patch = self.code_editor.modify_snippet(
                file_path=_get_arg(params, "file_path", ""),
                target_snippet=_get_arg(params, "target_snippet", ""),
                replacement_snippet=_get_arg(params, "replacement_snippet", ""),
            )
            applied = self.code_editor.apply_patch(patch)
            return ToolResult.ok(
                data={
                    "patch_id": applied.id,
                    "file_path": applied.file_path,
                    "backup_path": applied.backup_path,
                    "status": applied.status,
                    "diff": applied.diff,
                },
                message=f"Applied changes to {applied.file_path} (Backup: {applied.backup_path})",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to apply edit: {e}")


# -----------------------------------------------------------------------------
# 10. Revert Code Edit Tool
# -----------------------------------------------------------------------------
class RevertCodeEditInput(BaseModel):
    patch_id: str = Field(..., description="Identifier of the applied patch to revert")


class RevertCodeEditTool(BaseTool):
    """Revert a previously applied code edit using its recovery backup."""

    def __init__(self, code_editor: Optional[CodeEditor] = None):
        self.code_editor = code_editor

    @property
    def name(self) -> str:
        return "revert_code_edit"

    @property
    def description(self) -> str:
        return "Revert a previously applied patch back to its backup state (requires user confirmation)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return RevertCodeEditInput

    def execute(self, params: Any) -> ToolResult:
        if not self.code_editor:
            return ToolResult.fail("CodeEditor is not available.")
        try:
            patch_id = _get_arg(params, "patch_id", "")
            repo = self.code_editor.workspace_manager.repository
            if not repo:
                return ToolResult.fail("Workspace repository not available to lookup patch.")
            patch_dict = repo.get_patch(patch_id)
            if not patch_dict:
                return ToolResult.fail(f"Patch with ID '{patch_id}' not found.")

            from app.developer.models import CodePatch
            patch = CodePatch(
                id=patch_dict["id"],
                workspace_id=patch_dict["workspace_id"],
                file_path=patch_dict["file_path"],
                original_content="",
                modified_content="",
                diff=patch_dict["diff_content"],
                backup_path=patch_dict["backup_path"],
            )
            self.code_editor.revert_patch(patch)
            return ToolResult.ok(
                data={"patch_id": patch_id, "status": "reverted"},
                message=f"Successfully reverted patch {patch_id} on {patch.file_path}",
            )
        except Exception as e:
            return ToolResult.fail(f"Revert failed: {e}")


# -----------------------------------------------------------------------------
# 11. Run Project Tests Tool
# -----------------------------------------------------------------------------
class RunProjectTestsInput(BaseModel):
    test_path_or_args: Optional[str] = Field(default=None, description="Optional specific test file or args")
    command_override: Optional[str] = Field(default=None, description="Optional custom test command override")


class RunProjectTestsTool(BaseTool):
    """Run test suite and parse structured test metrics (passed, failed, duration)."""

    def __init__(self, test_runner: Optional[TestRunner] = None):
        self.test_runner = test_runner

    @property
    def name(self) -> str:
        return "run_project_tests"

    @property
    def description(self) -> str:
        return "Run project tests (pytest, npm test, etc.) and return structured metrics."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return RunProjectTestsInput

    def execute(self, params: Any) -> ToolResult:
        if not self.test_runner:
            return ToolResult.fail("TestRunner is not available.")
        try:
            res = self.test_runner.run_tests(
                command_override=_get_arg(params, "command_override"),
                test_path_or_args=_get_arg(params, "test_path_or_args"),
            )
            return ToolResult.ok(
                data={
                    "success": res.success,
                    "passed": res.passed,
                    "failed": res.failed,
                    "errors": res.errors,
                    "exit_code": res.exit_code,
                    "duration": res.duration,
                    "summary": res.summary,
                    "raw_output": res.raw_output,
                },
                message=res.summary,
            )
        except Exception as e:
            return ToolResult.fail(f"Test run failed: {e}")


# -----------------------------------------------------------------------------
# 12. Diagnose Error Tool
# -----------------------------------------------------------------------------
class DiagnoseErrorInput(BaseModel):
    error_text: str = Field(..., description="Raw build log, traceback, or test failure output")


class DiagnoseErrorTool(BaseTool):
    """Diagnose runtime/test errors, pinpoint failing source line, and suggest fix."""

    def __init__(self, analyzer: Optional[ProjectAnalyzer] = None):
        self.analyzer = analyzer

    @property
    def name(self) -> str:
        return "diagnose_error"

    @property
    def description(self) -> str:
        return "Parse a build/test error or stack trace, locate source code, and suggest fix."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return DiagnoseErrorInput

    def execute(self, params: Any) -> ToolResult:
        if not self.analyzer:
            return ToolResult.fail("ProjectAnalyzer is not available.")
        try:
            error_text = _get_arg(params, "error_text", "")
            diagnosis = self.analyzer.diagnose_error(error_text)
            return ToolResult.ok(
                data={
                    "error_type": diagnosis.error_type,
                    "error_message": diagnosis.error_message,
                    "source_file": diagnosis.source_file,
                    "line_number": diagnosis.line_number,
                    "explanation": diagnosis.explanation,
                    "suggested_fix": diagnosis.suggested_fix,
                    "relevant_code": diagnosis.relevant_code_snippet,
                },
                message=f"Diagnosis: {diagnosis.explanation}\nSuggested Fix: {diagnosis.suggested_fix}",
            )
        except Exception as e:
            return ToolResult.fail(f"Diagnosis failed: {e}")


# -----------------------------------------------------------------------------
# 13. Git Status Tool
# -----------------------------------------------------------------------------
class GitStatusInput(BaseModel):
    pass


class GitStatusTool(BaseTool):
    """Inspect Git branch, staged, modified, and untracked files."""

    def __init__(self, git_manager: Optional[GitManager] = None):
        self.git_manager = git_manager

    @property
    def name(self) -> str:
        return "git_status"

    @property
    def description(self) -> str:
        return "Check current Git branch and modified/staged/untracked files."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GitStatusInput

    def execute(self, params: Any) -> ToolResult:
        if not self.git_manager:
            return ToolResult.fail("GitManager is not available.")
        try:
            status = self.git_manager.get_status()
            return ToolResult.ok(data=status, message=status.get("summary", "Git status retrieved."))
        except Exception as e:
            return ToolResult.fail(f"Failed to check git status: {e}")


# -----------------------------------------------------------------------------
# 14. Git Diff Tool
# -----------------------------------------------------------------------------
class GitDiffInput(BaseModel):
    staged: Optional[bool] = Field(default=False, description="Inspect staged changes instead of working tree")
    file_path: Optional[str] = Field(default=None, description="Optional specific file to view diff for")


class GitDiffTool(BaseTool):
    """Inspect working tree or staged Git diffs."""

    def __init__(self, git_manager: Optional[GitManager] = None):
        self.git_manager = git_manager

    @property
    def name(self) -> str:
        return "git_diff"

    @property
    def description(self) -> str:
        return "Inspect working tree or staged Git diffs for recent changes."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GitDiffInput

    def execute(self, params: Any) -> ToolResult:
        if not self.git_manager:
            return ToolResult.fail("GitManager is not available.")
        try:
            diff_text = self.git_manager.get_diff(
                staged=_get_arg(params, "staged", False) or False,
                file_path=_get_arg(params, "file_path"),
            )
            return ToolResult.ok(
                data={"diff": diff_text},
                message=diff_text if diff_text.strip() else "Working tree clean; no changes.",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to get git diff: {e}")


# -----------------------------------------------------------------------------
# 15. Git Log Tool
# -----------------------------------------------------------------------------
class GitLogInput(BaseModel):
    limit: Optional[int] = Field(default=10, ge=1, le=50, description="Number of recent commits to retrieve")


class GitLogTool(BaseTool):
    """Inspect recent Git commit history."""

    def __init__(self, git_manager: Optional[GitManager] = None):
        self.git_manager = git_manager

    @property
    def name(self) -> str:
        return "git_log"

    @property
    def description(self) -> str:
        return "Retrieve recent commit history (hash, author, date, message)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GitLogInput

    def execute(self, params: Any) -> ToolResult:
        if not self.git_manager:
            return ToolResult.fail("GitManager is not available.")
        try:
            limit = _get_arg(params, "limit", 10) or 10
            commits = self.git_manager.get_log(max_commits=limit)
            return ToolResult.ok(
                data={"commits": commits, "count": len(commits)},
                message=f"Retrieved {len(commits)} recent commit(s)",
            )
        except Exception as e:
            return ToolResult.fail(f"Failed to retrieve git log: {e}")


# -----------------------------------------------------------------------------
# 16. Git Commit Tool
# -----------------------------------------------------------------------------
class GitCommitInput(BaseModel):
    message: str = Field(..., description="Commit message describing changes")
    stage_all: Optional[bool] = Field(default=False, description="Stage all modified/untracked files before commit")


class GitCommitTool(BaseTool):
    """Commit changes to the local repository (Requires Confirmation)."""

    def __init__(self, git_manager: Optional[GitManager] = None):
        self.git_manager = git_manager

    @property
    def name(self) -> str:
        return "git_commit"

    @property
    def description(self) -> str:
        return "Commit staged changes to local Git repository (requires user confirmation)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GitCommitInput

    def execute(self, params: Any) -> ToolResult:
        if not self.git_manager:
            return ToolResult.fail("GitManager is not available.")
        try:
            msg = _get_arg(params, "message", "")
            stage_all = _get_arg(params, "stage_all", False) or False
            res = self.git_manager.commit(message=msg, stage_all=stage_all)
            if res["success"]:
                return ToolResult.ok(data=res, message=f"Committed: {msg}")
            else:
                return ToolResult.fail(f"Commit failed: {res.get('stderr') or res.get('stdout')}")
        except Exception as e:
            return ToolResult.fail(f"Failed to commit: {e}")
