"""Natural language and patterned file search tool for Windows desktop.

Provides safe, read-only file search across user directories or targeted folders
with support for natural language terms, file extensions, and filename matching.
"""

from datetime import datetime
import fnmatch
import os
from pathlib import Path
import re
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.file_search")

# Common extension aliases for natural language queries
COMMON_EXTENSIONS: dict[str, list[str]] = {
    "pdf": [".pdf"],
    "pdfs": [".pdf"],
    "word": [".docx", ".doc"],
    "doc": [".docx", ".doc"],
    "docs": [".docx", ".doc"],
    "document": [".docx", ".doc", ".pdf", ".txt"],
    "documents": [".docx", ".doc", ".pdf", ".txt"],
    "excel": [".xlsx", ".xls", ".csv"],
    "spreadsheet": [".xlsx", ".xls", ".csv"],
    "spreadsheets": [".xlsx", ".xls", ".csv"],
    "powerpoint": [".pptx", ".ppt"],
    "presentation": [".pptx", ".ppt"],
    "image": [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"],
    "images": [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"],
    "photo": [".png", ".jpg", ".jpeg"],
    "photos": [".png", ".jpg", ".jpeg"],
    "text": [".txt", ".md", ".log"],
    "python": [".py"],
    "audio": [".mp3", ".wav", ".flac", ".m4a"],
    "video": [".mp4", ".mkv", ".mov", ".avi"],
    "zip": [".zip", ".tar", ".gz", ".7z", ".rar"],
}

# Directories to skip by default to prevent scanning bloat or permission crashes
DEFAULT_EXCLUDE_DIRS = {
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".idea",
    ".vscode",
    "appdata",
    "$recycle.bin",
    "system volume information",
    "windows",
}


class FileSearchInput(BaseModel):
    """Input parameters for FileSearchTool."""
    query: str = Field(
        ...,
        description="Search query, filename, pattern (e.g. '*.pdf', 'project', 'budget.xlsx', 'Find my PDF files')",
    )
    search_directory: Optional[str] = Field(
        default=None,
        description="Optional directory to search in. If not specified, searches user folders (Desktop, Documents, Downloads, current project).",
    )
    file_extension: Optional[str] = Field(
        default=None,
        description="Optional specific extension to filter by (e.g. '.pdf', '.docx', '.py').",
    )
    max_results: int = Field(
        default=50,
        ge=1,
        le=200,
        description="Maximum number of search results to return.",
    )
    include_hidden: bool = Field(
        default=False,
        description="Whether to include hidden and system files/directories.",
    )


class FileSearchTool(BaseTool):
    """Safe, read-only file search tool supporting natural language and pattern matching."""

    @property
    def name(self) -> str:
        return "file_search"

    @property
    def description(self) -> str:
        return (
            "Search for files on the computer by keyword, pattern, or natural language query "
            "(e.g. 'Find my PDF files', 'budget.xlsx', 'project'). Safe and strictly read-only."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return FileSearchInput

    @staticmethod
    def _parse_query_intent(query_str: str) -> tuple[list[str], list[str]]:
        """Extract target keywords and inferred extensions from natural language query.
        
        Returns:
            (keywords, target_extensions)
        """
        raw = query_str.strip()
        # Remove common conversational prefixes
        prefixes = [
            "find my ", "find files named ", "find file named ", "find all ",
            "find the ", "find ", "search for ", "search ", "locate ", "look for ",
        ]
        cleaned = raw.lower()
        for p in prefixes:
            if cleaned.startswith(p):
                cleaned = cleaned[len(p):].strip()
                break

        # Remove trailing words like "files", "documents" if preceded by extension name
        words = re.findall(r"[\w\.\*\-]+", cleaned)
        keywords: list[str] = []
        extensions: list[str] = []

        for word in words:
            # Check for direct extension specification (e.g. *.pdf, .pdf)
            if word.startswith("*."):
                extensions.append(word[1:])
            elif word.startswith(".") and len(word) > 1:
                extensions.append(word)
            elif word in COMMON_EXTENSIONS:
                extensions.extend(COMMON_EXTENSIONS[word])
            elif word not in ("file", "files", "my", "all", "named", "the"):
                keywords.append(word)

        return keywords, list(set(extensions))

    def _get_search_roots(self, specified_dir: Optional[str]) -> list[Path]:
        """Resolve safe search root directories."""
        if specified_dir:
            p = Path(specified_dir).expanduser().resolve()
            if p.is_dir():
                return [p]
            elif p.is_file():
                return [p.parent]
            else:
                return []

        home = Path.home()
        candidates = [
            home / "Desktop",
            home / "Documents",
            home / "Downloads",
        ]
        cwd = Path.cwd()
        cwd_str = str(cwd.resolve()).lower()
        forbidden = [
            os.environ.get("SystemRoot", r"C:\Windows").lower(),
            os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32").lower(),
            os.environ.get("ProgramFiles", r"C:\Program Files").lower(),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)").lower(),
        ]
        if not any(cwd_str == f or cwd_str.startswith(f + "\\") for f in forbidden if f):
            candidates.append(cwd)
        valid_roots = []
        seen = set()
        for cand in candidates:
            if cand.exists() and cand.is_dir():
                resolved = cand.resolve()
                if resolved not in seen:
                    valid_roots.append(resolved)
                    seen.add(resolved)
        return valid_roots

    def execute(self, params: FileSearchInput) -> ToolResult:
        query_text = params.query.strip()
        if not query_text:
            return ToolResult.fail("Search query cannot be empty.")

        # Determine target extensions and keywords
        keywords, inferred_exts = self._parse_query_intent(query_text)
        
        target_exts = list(inferred_exts)
        if params.file_extension:
            ext = params.file_extension.strip().lower()
            if not ext.startswith("."):
                ext = f".{ext}"
            target_exts.append(ext)
        target_exts = list(set(target_exts))

        roots = self._get_search_roots(params.search_directory)
        if not roots:
            return ToolResult.fail(
                f"Specified search directory '{params.search_directory}' does not exist or is not accessible."
            )

        matches: list[dict[str, Any]] = []
        max_limit = params.max_results
        max_scan_depth = 5

        for root in roots:
            if len(matches) >= max_limit:
                break

            for dirpath, dirnames, filenames in os.walk(str(root)):
                current_depth = len(Path(dirpath).relative_to(root).parts)
                if current_depth > max_scan_depth:
                    dirnames.clear()
                    continue

                # Filter out excluded/hidden directories in-place
                if not params.include_hidden:
                    dirnames[:] = [
                        d for d in dirnames
                        if not d.startswith(".")
                        and d.lower() not in DEFAULT_EXCLUDE_DIRS
                    ]

                for fname in filenames:
                    if not params.include_hidden and fname.startswith("."):
                        continue

                    fname_lower = fname.lower()
                    file_path = Path(dirpath) / fname

                    # Check extension filter
                    if target_exts:
                        if not any(fname_lower.endswith(ext.lower()) for ext in target_exts):
                            continue

                    # Check keyword filters
                    if keywords:
                        # If specific content keywords exist alongside generic terms (e.g. 'Shri Enterprises' + 'project'),
                        # prioritize specific keywords so files like 'shri_enterprises_report.pdf' match.
                        generic_terms = {"project", "document", "documents", "item", "items", "data", "folder"}
                        specific_kw = [k for k in keywords if k.lower() not in generic_terms]
                        active_keywords = specific_kw if specific_kw else keywords

                        matched_kw = True
                        for kw in active_keywords:
                            if "*" in kw or "?" in kw:
                                if not fnmatch.fnmatch(fname_lower, kw.lower()):
                                    matched_kw = False
                                    break
                            else:
                                if kw.lower() not in fname_lower:
                                    matched_kw = False
                                    break
                        if not matched_kw:
                            continue

                    # Gather safe file metadata
                    try:
                        stat = file_path.stat()
                        matches.append({
                            "name": fname,
                            "path": str(file_path),
                            "extension": file_path.suffix.lower(),
                            "size_bytes": stat.st_size,
                            "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                        })
                    except (OSError, PermissionError):
                        continue

                    if len(matches) >= max_limit:
                        break

        logger.info(
            f"File search for query='{query_text}' completed. Found {len(matches)} files.",
            event="file_search_completed",
            query=query_text,
            count=len(matches),
        )

        return ToolResult.ok(
            data={
                "query": query_text,
                "keywords": keywords,
                "target_extensions": target_exts,
                "searched_roots": [str(r) for r in roots],
                "count": len(matches),
                "matches": matches,
            },
            message=f"Found {len(matches)} matching file(s).",
        )
