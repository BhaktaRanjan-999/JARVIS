"""Controlled code reading, chunking, symbol definition search, and code grep."""

import os
from pathlib import Path
import re
from typing import Any, Optional

from app.developer.models import CodeSearchMatch
from app.developer.workspace import WorkspaceManager
from app.logging import get_logger

logger = get_logger("developer.code_reader")


class CodeReader:
    """Provides bounded, security-contained reading and semantic searching of workspace source code."""

    def __init__(self, workspace_manager: WorkspaceManager):
        self.workspace_manager = workspace_manager

    def read_file(
        self,
        file_path: str | Path,
        start_line: int = 1,
        end_line: Optional[int] = None,
        max_lines: int = 300,
    ) -> dict[str, Any]:
        """Read a bounded range of lines from a workspace file."""
        resolved = self.workspace_manager.validate_and_resolve_path(file_path)

        if not resolved.is_file():
            raise FileNotFoundError(f"Source file not found: {file_path}")

        try:
            with open(resolved, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except Exception as e:
            logger.error(f"Failed to read file {resolved}: {e}")
            raise

        total_lines = len(lines)
        s_idx = max(1, start_line) - 1
        e_idx = total_lines if end_line is None else min(total_lines, end_line)

        # Enforce max_lines clamp to protect AI context window
        if (e_idx - s_idx) > max_lines:
            e_idx = s_idx + max_lines

        selected_lines = lines[s_idx:e_idx]
        numbered_content = "".join(f"{s_idx + i + 1:4d} | {line}" for i, line in enumerate(selected_lines))

        return {
            "file_path": str(resolved),
            "relative_path": resolved.relative_to(self.workspace_manager.active_workspace.root_path).as_posix(),
            "total_lines": total_lines,
            "start_line": s_idx + 1,
            "end_line": e_idx,
            "line_count": len(selected_lines),
            "content": "".join(selected_lines),
            "formatted": numbered_content,
        }

    def search_code(
        self,
        query: str,
        path_pattern: Optional[str] = None,
        is_regex: bool = False,
        max_results: int = 50,
        context_lines: int = 2,
    ) -> list[CodeSearchMatch]:
        """Search text or regex across workspace files with surrounding context lines."""
        if not self.workspace_manager.active_workspace:
            raise ValueError("No active workspace.")

        root = self.workspace_manager.active_workspace.root_path
        flags = re.IGNORECASE
        compiled_pattern = None

        if is_regex:
            try:
                compiled_pattern = re.compile(query, flags)
            except re.error as e:
                raise ValueError(f"Invalid regular expression '{query}': {e}")
        else:
            lower_query = query.lower()

        matches: list[CodeSearchMatch] = []

        # Walk workspace files (skipping ignored/secret dirs)
        from app.developer.indexer import ProjectIndexer
        ignored = ProjectIndexer.DEFAULT_IGNORED_DIRS

        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in ignored
                and not self.workspace_manager.secret_protector.is_secret_file(d)
            ]

            for fname in filenames:
                if len(matches) >= max_results:
                    break

                full_p = Path(dirpath) / fname
                if self.workspace_manager.secret_protector.is_secret_file(full_p):
                    continue

                rel_str = full_p.relative_to(root).as_posix()
                if path_pattern and not re.search(path_pattern, rel_str, re.IGNORECASE):
                    continue

                # Skip large or binary files
                try:
                    if full_p.stat().st_size > 1_500_000:  # > 1.5MB
                        continue
                    with open(full_p, "r", encoding="utf-8", errors="replace") as f:
                        file_lines = f.readlines()
                except Exception:
                    continue

                for idx, line in enumerate(file_lines):
                    is_match = False
                    if compiled_pattern:
                        if compiled_pattern.search(line):
                            is_match = True
                    else:
                        if lower_query in line.lower():
                            is_match = True

                    if is_match:
                        c_start = max(0, idx - context_lines)
                        c_end = min(len(file_lines), idx + context_lines + 1)
                        before = [file_lines[i].rstrip("\r\n") for i in range(c_start, idx)]
                        after = [file_lines[i].rstrip("\r\n") for i in range(idx + 1, c_end)]

                        matches.append(
                            CodeSearchMatch(
                                file_path=rel_str,
                                line_number=idx + 1,
                                line_content=line.rstrip("\r\n"),
                                context_before=before,
                                context_after=after,
                            )
                        )
                        if len(matches) >= max_results:
                            break

        return matches

    def find_definitions(
        self,
        symbol_name: str,
        max_results: int = 20,
    ) -> list[CodeSearchMatch]:
        """Find class, function, or interface definitions for a symbol."""
        # Generic multi-language definition pattern
        # e.g.: def symbol, class symbol, function symbol, const symbol =, interface symbol
        pattern = rf"\b(def|class|function|interface|type|struct|enum|const|let|var)\s+{re.escape(symbol_name)}\b"
        return self.search_code(query=pattern, is_regex=True, max_results=max_results, context_lines=3)
