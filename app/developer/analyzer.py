"""Project architecture analysis and error diagnostics workflow."""

from pathlib import Path
import re
from typing import Any, Optional

from app.developer.code_reader import CodeReader
from app.developer.detector import ProjectDetector
from app.developer.indexer import ProjectIndexer
from app.developer.models import ErrorDiagnosis, ProjectMetadata
from app.developer.workspace import WorkspaceManager
from app.logging import get_logger

logger = get_logger("developer.analyzer")


class ProjectAnalyzer:
    """Analyzes workspace architecture and performs automated root-cause error diagnostics."""

    def __init__(
        self,
        workspace_manager: WorkspaceManager,
        code_reader: CodeReader,
        indexer: Optional[ProjectIndexer] = None,
    ):
        self.workspace_manager = workspace_manager
        self.code_reader = code_reader
        self.indexer = indexer or ProjectIndexer()

    def analyze_project(self) -> dict[str, Any]:
        """Perform comprehensive project architecture analysis."""
        if not self.workspace_manager.active_workspace:
            raise ValueError("No active project workspace opened.")

        root = self.workspace_manager.active_workspace.root_path
        metadata = ProjectDetector.detect(root)
        index = self.indexer.index_workspace(root, workspace_id=self.workspace_manager.active_workspace.id)

        # Identify major modules / directories
        major_modules = []
        for item in sorted(root.iterdir()):
            if item.is_dir() and item.name not in ProjectIndexer.DEFAULT_IGNORED_DIRS and not item.name.startswith("."):
                major_modules.append(item.name)

        # Build clean summary
        summary_lines = [
            f"# Project Architecture: {self.workspace_manager.active_workspace.name}",
            f"- **Type**: {metadata.project_type.value.upper()}",
            f"- **Languages**: {', '.join(metadata.languages) if metadata.languages else 'None detected'}",
            f"- **Frameworks**: {', '.join(metadata.frameworks) if metadata.frameworks else 'None detected'}",
            f"- **Package Manager**: {metadata.package_manager or 'Standard'}",
            f"- **Test Frameworks**: {', '.join(metadata.test_frameworks) if metadata.test_frameworks else 'None detected'}",
            f"- **Entry Points**: {', '.join(metadata.entry_points) if metadata.entry_points else 'None'}",
            f"- **Total Indexed Files**: {index.total_files}",
            f"  - Source: {index.categories.get('source', 0)}",
            f"  - Tests: {index.categories.get('test', 0)}",
            f"  - Config: {index.categories.get('config', 0)}",
            f"  - Docs: {index.categories.get('doc', 0)}",
            f"- **Major Modules**: {', '.join(major_modules) if major_modules else 'Root flat structure'}",
        ]
        if metadata.git_info:
            summary_lines.append(f"- **Git Branch**: {metadata.git_info.get('branch', 'unknown')}")

        summary_md = "\n".join(summary_lines)

        return {
            "name": self.workspace_manager.active_workspace.name,
            "root_path": str(root),
            "metadata": metadata.to_dict(),
            "file_counts": index.categories,
            "languages": index.languages,
            "major_modules": major_modules,
            "summary_markdown": summary_md,
        }

    def diagnose_error(self, error_text: str) -> ErrorDiagnosis:
        """Parse build/test/runtime error text, pinpoint source code, and suggest fix."""
        raw = error_text.strip()

        # 1. Python Traceback: File "path/to/file.py", line 42, in func
        py_match = list(re.finditer(r'File\s+["\']([^"\']+\.py)["\'],\s+line\s+(\d+)(?:,\s+in\s+([a-zA-Z0-9_<>\.]+))?', raw))
        source_file = None
        line_num = None

        if py_match:
            # Pick the deepest frame (last match in traceback)
            last_frame = py_match[-1]
            raw_file = last_frame.group(1)
            line_num = int(last_frame.group(2))
            source_file = self._resolve_relative_source(raw_file)

        # 2. JavaScript/Node stack trace: at Object.<anonymous> (path/to/file.js:42:15)
        if not source_file:
            js_match = list(re.finditer(r'(?:at\s+.*?\()?([a-zA-Z0-9_\-\./\\:]+\.(?:js|ts|jsx|tsx)):(\d+)(?::\d+)?\)?', raw))
            if js_match:
                last_js = js_match[-1]
                source_file = self._resolve_relative_source(last_js.group(1))
                line_num = int(last_js.group(2))

        # Extract error message / exception name
        error_type = "RuntimeError"
        error_message = raw.splitlines()[-1] if raw.splitlines() else raw
        for exc in ("AssertionError", "TypeError", "ValueError", "KeyError", "AttributeError", "ImportError", "IndexError", "FileNotFoundError", "ZeroDivisionError", "SyntaxError"):
            if exc in raw:
                error_type = exc
                break

        # Read surrounding code if source file exists
        code_snippet = None
        if source_file and line_num and self.workspace_manager.active_workspace:
            try:
                read_res = self.code_reader.read_file(
                    source_file,
                    start_line=max(1, line_num - 3),
                    end_line=line_num + 3,
                )
                code_snippet = read_res.get("formatted")
            except Exception:
                pass

        # Generate explanation and suggested fix
        explanation, suggested_fix = self._generate_analysis(error_type, error_message, source_file, line_num)

        return ErrorDiagnosis(
            error_type=error_type,
            error_message=error_message,
            explanation=explanation,
            suggested_fix=suggested_fix,
            source_file=source_file,
            line_number=line_num,
            relevant_code_snippet=code_snippet,
        )

    def _resolve_relative_source(self, raw_path: str) -> Optional[str]:
        """Convert an absolute or relative stack trace path into a workspace-relative path if found."""
        p = Path(raw_path)
        if not self.workspace_manager.active_workspace:
            return p.name

        root = self.workspace_manager.active_workspace.root_path
        try:
            return p.resolve().relative_to(root).as_posix()
        except Exception:
            # Check if file exists inside root with matching name
            for candidate in root.rglob(p.name):
                return candidate.relative_to(root).as_posix()
            return p.name

    def _generate_analysis(
        self, error_type: str, error_msg: str, file_path: Optional[str], line_num: Optional[int]
    ) -> tuple[str, str]:
        loc_str = f" in `{file_path}` at line {line_num}" if file_path and line_num else ""

        if error_type == "ZeroDivisionError":
            return (
                f"Division by zero encountered{loc_str}.",
                "Add a guard clause checking that the denominator is not zero prior to division.",
            )
        elif error_type == "KeyError":
            return (
                f"Missing dictionary key `{error_msg}`{loc_str}.",
                "Use `.get(key, default)` or verify that the dictionary contains the expected key.",
            )
        elif error_type == "AttributeError":
            return (
                f"Attribute error encountered{loc_str}: {error_msg}.",
                "Verify object initialization and ensure the object is not `None` before accessing attributes.",
            )
        elif error_type == "AssertionError":
            return (
                f"Test assertion failed{loc_str}: {error_msg}.",
                "Inspect expected vs actual values in test assertion and verify underlying implementation logic.",
            )
        elif error_type == "TypeError":
            return (
                f"Type error occurred{loc_str}: {error_msg}.",
                "Check function argument types and ensure proper type casting or None checks.",
            )
        else:
            return (
                f"Exception of type `{error_type}` occurred{loc_str}: {error_msg}.",
                "Inspect the failing line and ensure all input values and dependencies are valid.",
            )
